from rest_framework.permissions import BasePermission

from .models import RoleCode


def require_roles(*codes):
    """دسترسی مبتنی بر نقش. اگر نقش کارمندی مطرح باشد، نشست باید با MFA ساخته شده باشد.
    دسترسی سطح رکورد (مالکیت/ارجاع) جداگانه در سرویس‌ها بررسی می‌شود."""
    wanted = set(codes)

    class _RequireRoles(BasePermission):
        def has_permission(self, request, view):
            user = request.user
            if not (user and user.is_authenticated):
                return False
            matched = user.role_codes() & wanted
            if not matched:
                return False
            if matched & RoleCode.STAFF:
                return bool(request.auth and getattr(request.auth, "mfa_verified_at", None))
            return True

    _RequireRoles.__name__ = "RequireRoles_" + "_".join(sorted(wanted))
    return _RequireRoles
