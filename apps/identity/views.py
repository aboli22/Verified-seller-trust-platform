from django.db.models import Q
from django.http import HttpResponse
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import RoleCode
from apps.accounts.permissions import require_roles
from apps.core.exceptions import DomainError
from apps.core.utils import client_ip
from apps.workflow.models import StatusHistory

from . import services as svc
from .models import Document, Person, VerificationRequest, VStatus
from .serializers import (DecisionSerializer, DocumentUploadSerializer, IdentityInSerializer, PersonInSerializer,
                          SupplementSerializer, VerificationCreateSerializer)


def _ctx(request):
    return {"ip": client_ip(request), "correlation_id": request.correlation_id}


def _person_data(p):
    return {"id": str(p.id), "person_type": p.person_type, "display_name": p.display_name,
            "verification_status": p.verification_status, "verified_at": p.verified_at}


# ---------- کاربر ----------
class PersonMeView(APIView):
    def get(self, request):
        person = Person.objects.filter(user=request.user).first()
        if person is None:
            raise DomainError("NOT_FOUND", "پروفایل هنوز ساخته نشده است.", 404)
        return Response(_person_data(person))

    def put(self, request):
        s = PersonInSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        person = svc.upsert_person(request.user, s.validated_data["person_type"], s.validated_data["display_name"], **_ctx(request))
        return Response(_person_data(person))


class IdentityView(APIView):
    def put(self, request):
        s = IdentityInSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        svc.upsert_identity(request.user, **s.validated_data, **_ctx(request))
        return Response({"saved": True})


class DocumentView(APIView):
    parser_classes = [MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"

    def post(self, request):
        s = DocumentUploadSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        doc = svc.upload_document(request.user, s.validated_data["file"], s.validated_data["kind"], **_ctx(request))
        return Response({"id": str(doc.id), "kind": doc.kind, "mime": doc.mime, "size": doc.size}, status=201)

    def get(self, request):
        docs = Document.objects.filter(owner=request.user, deleted_at__isnull=True).order_by("-uploaded_at")[:100]
        return Response([{"id": str(d.id), "kind": d.kind, "mime": d.mime, "size": d.size, "uploaded_at": d.uploaded_at} for d in docs])


class LivenessView(APIView):
    def post(self, request):
        ch = svc.issue_liveness(request.user, **_ctx(request))
        return Response({"id": str(ch.id), "code": ch.code, "expires_at": ch.expires_at}, status=201)


def _request_data(req):
    visible = req.status in (VStatus.VERIFIED, VStatus.REJECTED, VStatus.NEEDS_MORE_INFO)
    return {"id": str(req.id), "status": req.status, "submitted_at": req.submitted_at, "decision_at": req.decision_at,
            "decision_reason": req.decision_reason if visible else ""}


class VerificationCreateView(APIView):
    def post(self, request):
        s = VerificationCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        req = svc.submit_verification(request.user, s.validated_data["document_ids"], s.validated_data["liveness_id"], **_ctx(request))
        return Response(_request_data(req), status=201)


class VerificationMineView(APIView):
    def get(self, request):
        person = Person.objects.filter(user=request.user).first()
        rows = VerificationRequest.objects.filter(person=person).order_by("-submitted_at")[:20] if person else []
        return Response([_request_data(r) for r in rows])


class VerificationDetailView(APIView):
    def get(self, request, request_id):
        return Response(_request_data(svc.owner_request(request.user, request_id)))


class VerificationSupplementView(APIView):
    def post(self, request, request_id):
        s = SupplementSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        req = svc.supplement(request.user, request_id, s.validated_data["document_ids"], s.validated_data["note"], **_ctx(request))
        return Response(_request_data(req))


# ---------- کارشناس احراز هویت ----------
class _ReviewerView(APIView):
    permission_classes = [require_roles(RoleCode.ID_REVIEWER)]


class StaffVerificationListView(_ReviewerView):
    def get(self, request):
        status = request.query_params.get("status", VStatus.PENDING_VERIFICATION)
        if status not in VStatus.values:
            raise DomainError("VALIDATION_ERROR", "وضعیت نامعتبر است.", 400)
        try:
            page = max(int(request.query_params.get("page", 1)), 1)
            size = min(max(int(request.query_params.get("page_size", 20)), 1), 100)
        except ValueError:
            raise DomainError("VALIDATION_ERROR", "صفحه‌بندی نامعتبر است.", 400)
        qs = (VerificationRequest.objects.filter(status=status).select_related("person")
              .exclude(person__user=request.user)
              .filter(Q(assigned_reviewer__isnull=True) | Q(assigned_reviewer=request.user)))
        total = qs.count()
        rows = qs.order_by("submitted_at")[(page - 1) * size: page * size]
        return Response({"total": total, "page": page, "results": [
            {"id": str(r.id), "status": r.status, "submitted_at": r.submitted_at, "person_type": r.person.person_type,
             "display_name": r.person.display_name, "assigned_to_me": r.assigned_reviewer_id == request.user.id}
            for r in rows]})


class StaffVerificationClaimView(_ReviewerView):
    def post(self, request, request_id):
        req = svc.claim(request.user, request_id, **_ctx(request))
        return Response({"id": str(req.id), "status": req.status, "assigned_to_me": True})


class StaffVerificationDetailView(_ReviewerView):
    def get(self, request, request_id):
        req, identity = svc.review_detail(request.user, request_id, **_ctx(request))
        history = StatusHistory.objects.filter(entity_type="verification", entity_id=str(req.id)).values(
            "from_status", "to_status", "reason", "created_at")
        return Response({
            "id": str(req.id), "status": req.status, "submitted_at": req.submitted_at,
            "person": {"person_type": req.person.person_type, "display_name": req.person.display_name},
            "identity": identity,
            "liveness_code": req.liveness_challenge.code if req.liveness_challenge else None,
            "documents": [{"id": str(d.id), "kind": d.kind, "mime": d.mime, "size": d.size} for d in req.documents.all()],
            "history": list(history),
        })


class StaffVerificationDecisionView(_ReviewerView):
    def post(self, request, request_id):
        s = DecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        req = svc.decide(request.user, request_id, s.validated_data["decision"], s.validated_data["reason"], **_ctx(request))
        return Response({"id": str(req.id), "status": req.status})


class StaffDocumentContentView(_ReviewerView):
    def get(self, request, document_id):
        doc, data = svc.reviewer_document(request.user, document_id, **_ctx(request))
        response = HttpResponse(data, content_type=doc.mime)
        response["Content-Disposition"] = f'attachment; filename="{doc.id}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "no-store"
        return response
