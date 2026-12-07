from django.db import transaction
from django.utils import timezone

from apps.accounts.models import AccountStatus, MFADevice, Role, RoleCode, Session, User, UserRole
from apps.accounts.services_otp import normalize_phone
from apps.audit import services as audit
from apps.core.exceptions import DomainError
from apps.core.utils import mask_phone
from apps.workflow.services import transition

NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)
USER_TRANSITIONS = {
    AccountStatus.ACTIVE: (AccountStatus.LOCKED, AccountStatus.DISABLED),
    AccountStatus.LOCKED: (AccountStatus.ACTIVE, AccountStatus.DISABLED),
    AccountStatus.DISABLED: (AccountStatus.ACTIVE,),
}


def user_view(u):
    return {"id": str(u.id), "phone": mask_phone(u.phone), "email": u.email, "account_status": u.account_status,
            "roles": sorted(u.role_codes()), "has_mfa": u.mfa_devices.filter(confirmed_at__isnull=False).exists(),
            "created_at": u.created_at}


def list_users(query, page=1, size=20):
    """جست‌وجو فقط با شماره یا ایمیل دقیق؛ پیمایش آزاد داده شخصی ممکن نیست."""
    qs = User.objects.all()
    query = (query or "").strip()
    if query:
        if "@" in query:
            qs = qs.filter(email=query.lower())
        else:
            try:
                qs = qs.filter(phone=normalize_phone(query))
            except ValueError:
                raise DomainError("VALIDATION_ERROR", "عبارت جست‌وجو باید شماره موبایل یا ایمیل کامل باشد.", 400)
    total = qs.count()
    return total, list(qs.order_by("-created_at")[(page - 1) * size: page * size])


def _locked_target(admin, user_id):
    if str(user_id) == str(admin.id):
        raise DomainError("SELF_CHANGE_FORBIDDEN", "تغییر حساب خودتان از این مسیر مجاز نیست.", 403)
    u = User.objects.select_for_update().filter(pk=user_id).first()
    if u is None:
        raise NOT_FOUND
    return u


def _revoke_sessions(user):
    return Session.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())


def set_status(admin, user_id, status, reason, *, ip=None, correlation_id=""):
    if status not in AccountStatus.values:
        raise DomainError("INVALID_STATUS", "وضعیت نامعتبر است.", 400)
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "ثبت دلیل (حداقل ۱۰ نویسه) الزامی است.", 400)
    with transaction.atomic():
        u = _locked_target(admin, user_id)
        transition(u, status, allowed=USER_TRANSITIONS, reason=reason, actor_id=admin.id, entity_type="user",
                   field="account_status", ip=ip, correlation_id=correlation_id)
        if status != AccountStatus.ACTIVE:
            u.locked_until = None
        u.failed_login_count = 0
        u.save()
        if status != AccountStatus.ACTIVE:
            _revoke_sessions(u)  # دسترسی فعلی فوراً قطع می‌شود
    return u


def change_role(admin, user_id, role, action, reason, *, ip=None, correlation_id=""):
    if role not in RoleCode.STAFF:
        raise DomainError("ROLE_NOT_MANAGEABLE", "این نقش به‌صورت خودکار مدیریت می‌شود و از این مسیر قابل تغییر نیست.", 400)
    if action not in ("GRANT", "REVOKE"):
        raise DomainError("INVALID_ACTION", "عملیات نامعتبر است.", 400)
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "ثبت دلیل (حداقل ۱۰ نویسه) الزامی است.", 400)
    with transaction.atomic():
        u = _locked_target(admin, user_id)
        if action == "GRANT":
            if not u.email or not u.has_usable_password() or not MFADevice.objects.filter(user=u, confirmed_at__isnull=False).exists():
                raise DomainError("STAFF_CREDENTIALS_REQUIRED",
                                  "کاربر باید ابتدا با دستور create_staff رمز و تأیید دومرحله‌ای داشته باشد.", 409)
            r, _ = Role.objects.get_or_create(code=role, defaults={"name": role})
            _, created = UserRole.objects.get_or_create(user=u, role=r, defaults={"granted_by": admin})
            if not created:
                raise DomainError("ALREADY_ASSIGNED", "این نقش قبلاً داده شده است.", 409)
        else:
            deleted, _ = UserRole.objects.filter(user=u, role__code=role).delete()
            if not deleted:
                raise DomainError("NOT_ASSIGNED", "این نقش به کاربر داده نشده است.", 409)
            _revoke_sessions(u)  # نشست‌های قبلی با دسترسی قدیمی باطل می‌شوند
        audit.record("user.role_changed", actor_id=admin.id, entity_type="user", entity_id=u.id, ip=ip,
                     correlation_id=correlation_id, metadata={"role": role, "action": action, "reason": reason.strip()})
    return u


def revoke_sessions(admin, user_id, reason, *, ip=None, correlation_id=""):
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "ثبت دلیل (حداقل ۱۰ نویسه) الزامی است.", 400)
    with transaction.atomic():
        u = _locked_target(admin, user_id)
        n = _revoke_sessions(u)
        audit.record("user.sessions_revoked", actor_id=admin.id, entity_type="user", entity_id=u.id, ip=ip,
                     correlation_id=correlation_id, metadata={"count": n, "reason": reason.strip()})
    return n
