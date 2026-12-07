"""ورود کارمندی: رمز عبور (Argon2) -> توکن موقت MFA -> کد TOTP -> نشست MFA-شده."""
from datetime import timedelta

import jwt
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.core import crypto

from . import totp
from .models import MFADevice, User
from .services_otp import VerifyResult

OK, INVALID, MFA_REQUIRED = "OK", "INVALID", "MFA_REQUIRED"
_DUMMY = None


def _burn_time():
    """برای جلوگیری از افشای وجود حساب از روی زمان پاسخ، یک بررسی رمز ساختگی انجام می‌دهد."""
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = make_password("dcitp-timing-equalizer")
    check_password("x", _DUMMY)


def _register_failure(user, now):
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.failed_login_count += 1
        if locked.failed_login_count >= settings.STAFF_MAX_FAILURES:
            locked.locked_until = now + timedelta(seconds=settings.STAFF_LOCK_SECONDS)
            locked.failed_login_count = 0
        locked.save(update_fields=["failed_login_count", "locked_until", "updated_at"])


def _fail(action, user, ip, cid, reason):
    audit.record(action, actor_id=user.id if user else None, entity_type="user", entity_id=user.id if user else "",
                 ip=ip, correlation_id=cid, metadata={"reason": reason})
    return VerifyResult(INVALID, None)


def password_step(email: str, password: str, *, ip=None, correlation_id=""):
    now = timezone.now()
    user = User.objects.filter(email=(email or "").strip().lower()).first()
    if user is None or not user.is_staff_user():
        _burn_time()
        return _fail("auth.staff.failed", None, ip, correlation_id, "unknown_or_not_staff"), None
    if not user.is_active or (user.locked_until and user.locked_until > now):
        _burn_time()
        return _fail("auth.staff.failed", user, ip, correlation_id, "inactive_or_locked"), None
    if not user.has_usable_password() or not user.check_password(password):
        _register_failure(user, now)
        return _fail("auth.staff.failed", user, ip, correlation_id, "wrong_password"), None
    if not MFADevice.objects.filter(user=user, confirmed_at__isnull=False).exists():
        return _fail("auth.staff.failed", user, ip, correlation_id, "mfa_not_enrolled"), None
    token = jwt.encode(
        {"iss": "dcitp", "typ": "mfa_pending", "sub": str(user.id), "iat": int(now.timestamp()),
         "exp": int((now + timedelta(seconds=settings.MFA_PENDING_TTL_SECONDS)).timestamp())},
        settings.JWT_SIGNING_KEY, algorithm="HS256",
    )
    return VerifyResult(MFA_REQUIRED, user), token


def mfa_step(mfa_token: str, code: str, *, ip=None, correlation_id=""):
    now = timezone.now()
    try:
        claims = jwt.decode(mfa_token, settings.JWT_SIGNING_KEY, algorithms=["HS256"], issuer="dcitp",
                            options={"require": ["exp", "iat", "sub", "iss"]})
        if claims.get("typ") != "mfa_pending":
            raise jwt.InvalidTokenError("typ")
    except jwt.PyJWTError:
        return _fail("auth.staff.failed", None, ip, correlation_id, "bad_mfa_token")
    user = User.objects.filter(pk=claims["sub"]).first()
    if user is None or not user.is_active or (user.locked_until and user.locked_until > now):
        return _fail("auth.staff.failed", user, ip, correlation_id, "inactive_or_locked")

    step = None
    with transaction.atomic():
        device = MFADevice.objects.select_for_update().filter(user=user, confirmed_at__isnull=False).first()
        if device is not None:
            secret = crypto.decrypt_text(device.secret_enc, f"mfa:{user.id}")
            step = totp.verify(secret, code, last_used_step=device.last_used_step)
            if step is not None:
                device.last_used_step = step
                device.save(update_fields=["last_used_step"])
    if step is None:
        _register_failure(user, now)
        return _fail("auth.staff.failed", user, ip, correlation_id, "wrong_mfa_code")
    if user.failed_login_count:
        User.objects.filter(pk=user.pk).update(failed_login_count=0)
    return VerifyResult(OK, user)
