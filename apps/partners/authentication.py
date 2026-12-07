from django.core.cache import cache
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework.permissions import BasePermission
from rest_framework.throttling import BaseThrottle

from apps.core.utils import client_ip

from . import services
from .models import ApiClient

FAIL_LIMIT_PER_MIN = 60


class PartnerPrincipal:
    is_authenticated = True
    is_anonymous = False

    def __init__(self, client):
        self.client, self.pk, self.id = client, client.pk, client.pk


class ApiKeyAuthentication(BaseAuthentication):
    """Authorization: ApiKey <key>. هیچ‌گاه به احراز کاربر عادی برنمی‌گردد (کلید همکار و توکن کاربر جدا هستند)."""

    def authenticate_header(self, request):
        return "ApiKey"

    def authenticate(self, request):
        ip = client_ip(request) or "unknown"
        fail_key = f"apifail:{ip}:{services._minute()}"
        if (cache.get(fail_key) or 0) >= FAIL_LIMIT_PER_MIN:
            raise Throttled(wait=30)
        parts = request.META.get("HTTP_AUTHORIZATION", "").split()
        client = services.authenticate_key(parts[1], ip) if len(parts) == 2 and parts[0] == "ApiKey" else None
        if client is None:
            cache.add(fail_key, 0, timeout=70)
            try:
                cache.incr(fail_key)
            except ValueError:
                cache.set(fail_key, 1, timeout=70)
            raise AuthenticationFailed("invalid key")
        return PartnerPrincipal(client), client


class ApiClientThrottle(BaseThrottle):
    def allow_request(self, request, view):
        client = request.auth
        if not isinstance(client, ApiClient):
            return True
        allowed, remaining, retry = services.check_rate(client)
        request._rate_info = (client.rate_limit_per_min, remaining)
        self._wait = retry
        return allowed

    def wait(self):
        return getattr(self, "_wait", 60)


def require_scope(scope):
    class _Scope(BasePermission):
        def has_permission(self, request, view):
            return isinstance(request.auth, ApiClient) and scope in request.auth.scopes

    _Scope.__name__ = "RequireScope_" + scope.replace(":", "_")
    return _Scope
