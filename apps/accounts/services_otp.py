import hashlib
import hmac
import re
import secrets
from collections import namedtuple
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
import logging

from django.core.exceptions import ImproperlyConfigured

from apps.core.sms import get_sms_backend
from apps.core.utils import mask_phone

from .models import AccountStatus, OTPChallenge, Role, RoleCode, User, UserRole

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

VerifyResult = namedtuple("VerifyResult", "status user")
OK, INVALID, STAFF_STRONG_AUTH = "OK", "INVALID", "STAFF_STRONG_AUTH"


def normalize_digits(value: str) -> str:
    return (value or "").translate(_DIGITS)


def normalize_phone(raw: str) -> str:
    """شماره موبایل ایران را به E.164 تبدیل می‌کند؛ در غیر این صورت ValueError."""
    digits = re.sub(r"[\s\-()]", "", normalize_digits(raw))
    if re.fullmatch(r"09\d{9}", digits):
        return "+98" + digits[1:]
    if re.fullmatch(r"\+989\d{9}", digits):
        return digits
    if re.fullmatch(r"989\d{9}", digits):
        return "+" + digits
    if re.fullmatch(r"9\d{9}", digits):
        return "+98" + digits
    raise ValueError("invalid phone")


def _hash_code(phone: str, code: str) -> str:
    return hmac.new(settings.OTP_HMAC_KEY.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def request_otp(phone: str, *, ip=None, correlation_id=""):
    """همیشه بدون افشای وضعیت شماره برمی‌گردد (جلوگیری از شمارش کاربران). محدودیت‌ها بی‌صدا اعمال می‌شوند."""
    now = timezone.now()
    recent = OTPChallenge.objects.filter(phone=phone, created_at__gte=now - timedelta(hours=1))
    if recent.count() >= settings.OTP_MAX_PER_HOUR:
        audit.record("auth.otp.suppressed", entity_type="phone", entity_id=mask_phone(phone), ip=ip,
                     correlation_id=correlation_id, metadata={"reason": "hourly_limit"})
        return
    last = recent.order_by("-created_at").first()
    if last and (now - last.created_at).total_seconds() < settings.OTP_RESEND_COOLDOWN_SECONDS:
        return

    code = f"{secrets.randbelow(10**6):06d}"
    with transaction.atomic():
        OTPChallenge.objects.filter(phone=phone, consumed_at__isnull=True).update(consumed_at=now)
        challenge = OTPChallenge.objects.create(
            phone=phone, code_hash=_hash_code(phone, code), created_at=now,
            expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS), ip=ip,
        )
    try:
        get_sms_backend().send(phone, f"کد ورود شما: {code}\nاین کد را به هیچ‌کس ندهید.")
    except ImproperlyConfigured:
        raise  # خطای استقرار باید بلند و فوری دیده شود
    except Exception as exc:
        # خرابی درگاه: پاسخ همچنان یکسان است (عدم افشا)، ولی چالش حذف می‌شود تا کاربر منتظر زمان انتظار نماند؛ برای پایش ثبت می‌شود
        OTPChallenge.objects.filter(pk=challenge.pk).delete()
        logging.getLogger(__name__).error("ارسال پیامک ناموفق بود: %s", type(exc).__name__)
        audit.record("auth.otp.send_failed", entity_type="phone", entity_id=mask_phone(phone), ip=ip,
                     correlation_id=correlation_id, metadata={"error": type(exc).__name__})
        return
    audit.record("auth.otp.requested", entity_type="phone", entity_id=mask_phone(phone), ip=ip, correlation_id=correlation_id)


def verify_otp(phone: str, code: str, *, ip=None, correlation_id="") -> VerifyResult:
    """نتیجه را برمی‌گرداند و برای خطا استثنا پرتاب نمی‌کند؛ شمارنده تلاش‌ها باید حتماً commit شود."""
    now = timezone.now()
    matched = False
    with transaction.atomic():
        challenge = (
            OTPChallenge.objects.select_for_update()
            .filter(phone=phone, consumed_at__isnull=True, expires_at__gt=now)
            .order_by("-created_at").first()
        )
        if challenge is None:
            audit.record("auth.otp.failed", entity_type="phone", entity_id=mask_phone(phone), ip=ip,
                         correlation_id=correlation_id, metadata={"reason": "no_active_challenge"})
            return VerifyResult(INVALID, None)
        if challenge.attempts >= settings.OTP_MAX_ATTEMPTS:
            challenge.consumed_at = now
            challenge.save(update_fields=["consumed_at"])
            audit.record("auth.otp.failed", entity_type="phone", entity_id=mask_phone(phone), ip=ip,
                         correlation_id=correlation_id, metadata={"reason": "attempts_exhausted"})
            return VerifyResult(INVALID, None)
        challenge.attempts += 1
        matched = hmac.compare_digest(challenge.code_hash, _hash_code(phone, code))
        if matched:
            challenge.consumed_at = now
        challenge.save(update_fields=["attempts", "consumed_at"])

    if not matched:
        audit.record("auth.otp.failed", entity_type="phone", entity_id=mask_phone(phone), ip=ip,
                     correlation_id=correlation_id, metadata={"reason": "wrong_code"})
        return VerifyResult(INVALID, None)

    user = _get_or_create_user(phone, now)
    if not user.is_active:
        audit.record("auth.login.denied", actor_id=user.id, entity_type="user", entity_id=user.id, ip=ip,
                     correlation_id=correlation_id, metadata={"reason": "account_not_active"})
        return VerifyResult(INVALID, None)
    if user.is_staff_user():
        audit.record("auth.login.denied", actor_id=user.id, entity_type="user", entity_id=user.id, ip=ip,
                     correlation_id=correlation_id, metadata={"reason": "staff_requires_strong_auth"})
        return VerifyResult(STAFF_STRONG_AUTH, user)
    return VerifyResult(OK, user)


def _get_or_create_user(phone, now):
    with transaction.atomic():
        user = User.objects.select_for_update().filter(phone=phone).first()
        if user is None:
            user = User.objects.create_user(phone=phone, phone_verified_at=now)
            role, _ = Role.objects.get_or_create(code=RoleCode.PUBLIC_USER, defaults={"name": "کاربر عادی"})
            UserRole.objects.create(user=user, role=role)
        elif user.phone_verified_at is None:
            user.phone_verified_at = now
            user.save(update_fields=["phone_verified_at", "updated_at"])
    return user
