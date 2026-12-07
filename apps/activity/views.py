from django.http import HttpResponse
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import RoleCode
from apps.accounts.permissions import require_roles
from apps.core.exceptions import DomainError
from apps.core.utils import client_ip
from apps.workflow.models import StatusHistory

from . import public, services as svc
from .identifiers import parse_identifier
from .serializers import StatusChangeSerializer

NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)


def _ctx(request):
    return {"ip": client_ip(request), "correlation_id": request.correlation_id}


def _owner_view(obj):
    return {"identifier": obj.public_identifier, "status": public.effective_status(obj), "issued_at": obj.issued_at,
            "expires_at": obj.expires_at, "last_reviewed_at": obj.last_reviewed_at, "status_scope": obj.status_scope}


# ---------- عمومی (بدون ورود) ----------
class _Public(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "lookup"


class PublicActivityView(_Public):
    def get(self, request, identifier):
        ident = parse_identifier(identifier)  # قالب یا نویسه کنترلی نادرست: بدون مراجعه به پایگاه داده
        obj = public.lookup(ident) if ident else None
        if obj is None:
            raise NOT_FOUND
        response = Response(public.public_payload(obj))
        response["Cache-Control"] = "public, max-age=30"
        return response


class PublicQrView(_Public):
    def get(self, request, identifier):
        ident = parse_identifier(identifier)
        if ident is None or public.lookup(ident) is None:
            raise NOT_FOUND
        response = HttpResponse(public.qr_svg(ident), content_type="image/svg+xml")
        response["Cache-Control"] = "public, max-age=300"
        return response


class PublicAccountLinkView(_Public):
    def get(self, request, token):
        data = public.account_link_payload(token) if 8 <= len(token) <= 32 else None
        if data is None:
            raise NOT_FOUND
        response = Response(data)
        response["Cache-Control"] = "public, max-age=30"
        return response


# ---------- مالک ----------
class ActivityIdView(APIView):
    def get(self, request, business_id):
        _, obj, reasons = svc.current_for_owner(request.user, business_id)
        if obj is None:
            return Response({"issued": False, "eligible": not reasons, "missing": reasons})
        return Response({"issued": True, **_owner_view(obj)})

    def post(self, request, business_id):
        obj = svc.issue(request.user, business_id, **_ctx(request))
        return Response({"issued": True, **_owner_view(obj)}, status=201)


class ActivityIdRenewView(APIView):
    def post(self, request, business_id):
        return Response(_owner_view(svc.renew(request.user, business_id, **_ctx(request))))


# ---------- کارشناس رسیدگی ----------
class _CaseStaff(APIView):
    permission_classes = [require_roles(RoleCode.CASE_REVIEWER, RoleCode.ADMIN)]


class StaffActivityDetailView(_CaseStaff):
    def get(self, request, identifier):
        ident = parse_identifier(identifier)
        obj = public.lookup(ident) if ident else None
        if obj is None:
            raise NOT_FOUND
        history = StatusHistory.objects.filter(entity_type="activity_id", entity_id=str(obj.id)).values(
            "from_status", "to_status", "reason", "actor_id", "created_at")
        return Response({**_owner_view(obj), "business_id": str(obj.business_id), "business_name": obj.business.name,
                         "stored_status": obj.status, "history": list(history)})


class StaffActivityStatusView(_CaseStaff):
    def post(self, request, identifier):
        s = StatusChangeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        obj = svc.change_status(request.user, identifier, s.validated_data["to_status"], s.validated_data["reason"],
                                s.validated_data["scope"], **_ctx(request))
        return Response(_owner_view(obj))
