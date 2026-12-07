from datetime import timedelta

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RoleCode
from apps.accounts.permissions import require_roles
from apps.activity import public
from apps.activity.identifiers import parse_identifier
from apps.activity.models import ActivityID
from apps.channels.handles import normalize_handle
from apps.channels.models import DigitalAccount, OwnershipStatus
from apps.core.exceptions import DomainError
from apps.core.utils import client_ip
from django.utils import timezone

from . import services
from .authentication import ApiClientThrottle, ApiKeyAuthentication, require_scope
from .models import ApiClient, ApiUsageDaily
from .serializers import ClientCreateSerializer, ClientStatusSerializer

NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)


def _ctx(request):
    return {"ip": client_ip(request), "correlation_id": request.correlation_id}


# ---------- API همکار ----------
class PartnerView(APIView):
    authentication_classes = [ApiKeyAuthentication]
    throttle_classes = [ApiClientThrottle]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        client = getattr(request, "auth", None)
        if isinstance(client, ApiClient):
            info = getattr(request, "_rate_info", None)
            if info:
                response["X-RateLimit-Limit"], response["X-RateLimit-Remaining"] = str(info[0]), str(info[1])
            try:
                services.record_usage(client, response.status_code >= 400)
            except Exception:  # شمارش مصرف هرگز نباید پاسخ را خراب کند
                pass
        return response


class PartnerActivityView(PartnerView):
    permission_classes = [require_scope("activity:read")]

    def get(self, request, identifier):
        ident = parse_identifier(identifier)
        obj = public.lookup(ident) if ident else None
        if obj is None:
            raise NOT_FOUND
        data = public.public_payload(obj)
        for key in ("contact", "owner_display_name"):  # همکار اطلاعات تماس و نام نمایشی مالک را نمی‌گیرد
            data.pop(key, None)
        return Response(data)


class PartnerAccountLookupView(PartnerView):
    permission_classes = [require_scope("account:read")]

    def get(self, request):
        platform, handle = request.query_params.get("platform", ""), request.query_params.get("handle", "")
        try:
            norm = normalize_handle(platform, handle)
        except ValueError:
            raise DomainError("INVALID_HANDLE", "شناسه یا نشانی صفحه معتبر نیست.", 400)
        now = timezone.now()
        acc = (DigitalAccount.objects.select_related("business").filter(
            platform=platform, handle=norm, ownership_status=OwnershipStatus.VERIFIED, expires_at__gt=now).first())
        obj = ActivityID.objects.filter(business=acc.business).first() if acc else None
        if acc is None or obj is None or public.effective_status(obj, now) != "ACTIVE":
            return Response({"platform": platform, "handle": norm, "verified": False})
        return Response({"platform": platform, "handle": norm, "verified": True, "identifier": obj.public_identifier,
                         "business_name": acc.business.name, "verified_at": acc.verified_at, "expires_at": acc.expires_at,
                         "transaction_guarantee": False})


# ---------- مدیریت کلیدها (مدیر سامانه + MFA) ----------
class _Admin(APIView):
    permission_classes = [require_roles(RoleCode.ADMIN)]


def _client_view(c, calls_today=0):
    return {"id": str(c.id), "client_name": c.client_name, "client_status": c.client_status, "key_prefix": c.key_prefix,
            "scopes": c.scopes, "rate_limit_per_min": c.rate_limit_per_min, "allowed_ips": c.allowed_ips,
            "created_at": c.created_at, "expires_at": c.expires_at, "last_used_at": c.last_used_at,
            "revoked_at": c.revoked_at, "calls_today": calls_today}


class AdminClientListCreateView(_Admin):
    def get(self, request):
        today = timezone.now().date()
        usage = {u.client_id: u.calls for u in ApiUsageDaily.objects.filter(day=today)}
        return Response([_client_view(c, usage.get(c.id, 0)) for c in ApiClient.objects.order_by("client_name")])

    def post(self, request):
        s = ClientCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        client, key = services.create_client(request.user, d["client_name"], d["scopes"], d["rate_limit_per_min"],
                                             d["allowed_ips"], d["expires_in_days"], **_ctx(request))
        return Response({**_client_view(client), "api_key": key, "api_key_notice": "این کلید فقط همین یک بار نمایش داده می‌شود."}, status=201)


class AdminClientStatusView(_Admin):
    def post(self, request, client_id):
        s = ClientStatusSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        c = services.change_status(request.user, client_id, s.validated_data["status"], s.validated_data["reason"], **_ctx(request))
        return Response(_client_view(c))


class AdminClientRotateView(_Admin):
    def post(self, request, client_id):
        c, key = services.rotate_key(request.user, client_id, **_ctx(request))
        return Response({**_client_view(c), "api_key": key, "api_key_notice": "این کلید فقط همین یک بار نمایش داده می‌شود؛ کلید قبلی از همین لحظه کار نمی‌کند."})


class AdminClientUsageView(_Admin):
    def get(self, request, client_id):
        if not ApiClient.objects.filter(pk=client_id).exists():
            raise NOT_FOUND
        try:
            days = min(max(int(request.query_params.get("days", 30)), 1), 365)
        except ValueError:
            raise DomainError("VALIDATION_ERROR", "تعداد روز نامعتبر است.", 400)
        since = timezone.now().date() - timedelta(days=days)
        rows = ApiUsageDaily.objects.filter(client_id=client_id, day__gte=since).order_by("day")
        return Response([{"day": r.day, "calls": r.calls, "errors": r.errors} for r in rows])
