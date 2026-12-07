from django.http import HttpResponse
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import RoleCode
from apps.accounts.permissions import require_roles
from django.conf import settings

from apps.core import captcha
from apps.core.exceptions import DomainError
from apps.core.utils import client_ip
from apps.identity.models import Person
from apps.workflow.models import StatusHistory

from . import services as svc
from .models import Appeal, Complaint, ComplaintStatus
from .serializers import (AppealDecisionSerializer, AppealSerializer, DecisionSerializer, NoteSerializer, RequestInfoSerializer,
                          RespondSerializer, SubmitSerializer, TriageSerializer)


def _ctx(request):
    return {"ip": client_ip(request), "correlation_id": request.correlation_id}


# ---------- عمومی / کاربر ----------
class ComplaintSubmitView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "complaint_submit"

    def post(self, request):
        s = SubmitSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        if settings.CAPTCHA_ENABLED and not request.user.is_authenticated:
            if not captcha.verify_once(request.data.get("captcha")):
                raise DomainError("CAPTCHA_FAILED", "بررسی امنیتی ناموفق بود؛ صفحه را تازه کنید و دوباره تلاش کنید.", 400)
        c = svc.submit(request.user, **s.validated_data, **_ctx(request))
        return Response({"reference_number": c.reference_number, "status": c.status, "created_at": c.created_at}, status=201)


class ComplaintTrackView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "complaint_track"

    def get(self, request, reference):
        c = svc.get_by_reference(reference)
        role = svc.party_role(request.user, c)
        if role is None:
            return Response(svc.tracking_view(c))  # غیرطرف و ناشناس: فقط وضعیت
        return Response(svc.party_view(c, role))


class MyComplaintsView(APIView):
    def get(self, request):
        from django.db.models import Q

        person = Person.objects.filter(user=request.user).first()
        q = Q(reporter=request.user)
        if person:
            q |= Q(target_business__members__person=person, target_business__members__membership_status="ACTIVE")
        out = []
        for c in Complaint.objects.filter(q).distinct().order_by("-created_at")[:100]:
            role = svc.party_role(request.user, c)
            if role is None:
                continue
            out.append({"reference_number": c.reference_number, "status": c.status, "category": c.category, "my_role": role,
                        "created_at": c.created_at})
        return Response(out)


class ComplaintRespondView(APIView):
    def post(self, request, reference):
        s = RespondSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        c = svc.respond(request.user, reference, s.validated_data["text"], s.validated_data["document_ids"], **_ctx(request))
        return Response({"reference_number": c.reference_number, "status": c.status})


class ComplaintAppealView(APIView):
    def post(self, request, reference):
        s = AppealSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        a = svc.file_appeal(request.user, reference, s.validated_data["reason"], **_ctx(request))
        return Response({"appeal_id": str(a.id), "status": a.status}, status=201)


# ---------- کارشناس رسیدگی ----------
class _Case(APIView):
    permission_classes = [require_roles(RoleCode.CASE_REVIEWER, RoleCode.ADMIN)]


class StaffQueueView(_Case):
    def get(self, request):
        status = request.query_params.get("status", ComplaintStatus.SUBMITTED)
        if status not in ComplaintStatus.values:
            raise DomainError("VALIDATION_ERROR", "وضعیت نامعتبر است.", 400)
        try:
            page = max(int(request.query_params.get("page", 1)), 1)
        except ValueError:
            page = 1
        total, rows = svc.queue(request.user, status, page)
        return Response({"total": total, "page": page, "results": [
            {"id": str(c.id), "reference_number": c.reference_number, "category": c.category, "priority": c.priority,
             "status": c.status, "created_at": c.created_at, "assigned_to_me": c.assigned_to_id == request.user.id} for c in rows]})


class StaffDetailView(_Case):
    def get(self, request, complaint_id):
        c, contact = svc.staff_detail(request.user, complaint_id, **_ctx(request))
        reporter_name = None
        if c.reporter_id:
            reporter_name = Person.objects.filter(user_id=c.reporter_id).values_list("display_name", flat=True).first()
        history = StatusHistory.objects.filter(entity_type="complaint", entity_id=str(c.id)).values(
            "from_status", "to_status", "reason", "actor_id", "created_at")
        return Response({
            "id": str(c.id), "reference_number": c.reference_number, "status": c.status, "priority": c.priority,
            "category": c.category, "description": c.description, "created_at": c.created_at,
            "reporter": {"type": "USER" if c.reporter_id else "ANONYMOUS", "display_name": reporter_name, "contact": contact},
            "target": {"business_id": str(c.target_business_id) if c.target_business_id else None,
                       "business_name": c.target_business.name if c.target_business_id else None,
                       "platform": c.target_account.platform if c.target_account_id else c.target_platform,
                       "handle": c.target_account.handle if c.target_account_id else c.target_handle},
            "evidence": [{"document_id": str(e.document_id), "kind": e.document.kind, "size": e.document.size, "mime": e.document.mime, "party": e.party,
                          "submitted_at": e.submitted_at} for e in c.evidence.all()],
            "actions": [{"type": a.action_type, "by": a.actor_role, "audience": a.audience, "note": a.note, "created_at": a.created_at}
                        for a in c.actions.all()],
            "appeals": [{"id": str(a.id), "party": a.party, "status": a.status, "reason": a.reason, "decision": a.decision}
                        for a in c.appeals.all()],
            "outcome": c.outcome, "action_applied": c.action_applied, "history": list(history),
        })


class StaffTriageView(_Case):
    def post(self, request, complaint_id):
        s = TriageSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        c = svc.triage(request.user, complaint_id, s.validated_data["outcome"], s.validated_data["reason"], **_ctx(request))
        return Response({"id": str(c.id), "status": c.status})


class StaffStartView(_Case):
    def post(self, request, complaint_id):
        c = svc.start(request.user, complaint_id, **_ctx(request))
        return Response({"id": str(c.id), "status": c.status})


class StaffRequestInfoView(_Case):
    def post(self, request, complaint_id):
        s = RequestInfoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        c = svc.request_info(request.user, complaint_id, s.validated_data["party"], s.validated_data["note"], **_ctx(request))
        return Response({"id": str(c.id), "status": c.status})


class StaffNoteView(_Case):
    def post(self, request, complaint_id):
        s = NoteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        svc.add_note(request.user, complaint_id, s.validated_data["text"], **_ctx(request))
        return Response(status=204)


class StaffDecisionView(_Case):
    def post(self, request, complaint_id):
        s = DecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        c = svc.decide(request.user, complaint_id, d["outcome"], d["reason"], d["summary"], d["action"], d["scope"], **_ctx(request))
        return Response({"id": str(c.id), "status": c.status, "outcome": c.outcome, "action_applied": c.action_applied})


class StaffEvidenceView(_Case):
    def get(self, request, complaint_id, document_id):
        doc, data = svc.evidence_content(request.user, complaint_id, document_id, **_ctx(request))
        response = HttpResponse(data, content_type=doc.mime)
        response["Content-Disposition"] = f'attachment; filename="{doc.id}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "no-store"
        return response


class StaffAppealListView(_Case):
    def get(self, request):
        return Response([{"id": str(a.id), "party": a.party, "reason": a.reason, "filed_at": a.filed_at,
                          "complaint_id": str(a.complaint_id), "reference_number": a.complaint.reference_number}
                         for a in svc.open_appeals(request.user)])


class StaffAppealDecisionView(_Case):
    def post(self, request, appeal_id):
        s = AppealDecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        a = svc.decide_appeal(request.user, appeal_id, s.validated_data["decision"], s.validated_data["reason"], **_ctx(request))
        return Response({"id": str(a.id), "decision": a.decision})
