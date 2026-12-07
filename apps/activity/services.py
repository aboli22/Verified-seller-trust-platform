from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.business.models import Business
from apps.business.services import member_business
from apps.channels.models import DigitalAccount, OwnershipStatus
from apps.core.exceptions import DomainError
from apps.notifications.services import notify_business
from apps.identity.models import VStatus
from apps.workflow.models import StatusHistory
from apps.workflow.services import transition

from .identifiers import generate_identifier, parse_identifier
from .models import ActivityID, ActivityStatus as AS

NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)
ACTIVITY_TRANSITIONS = {
    AS.ACTIVE: (AS.SUSPENDED, AS.REVOKED, AS.EXPIRED),
    AS.SUSPENDED: (AS.ACTIVE, AS.REVOKED),
    AS.EXPIRED: (AS.ACTIVE, AS.REVOKED),
    AS.REVOKED: (),
}


def eligibility(biz):
    """دلایل واجد شرایط نبودن (لیست خالی = واجد شرایط). سیاست نهایی در تنظیمات قابل تغییر است."""
    reasons = []
    if biz.owner_person.verification_status != VStatus.VERIFIED:
        reasons.append("IDENTITY_NOT_VERIFIED")
    if settings.ACTIVITY_ID_REQUIRES_VERIFIED_ACCOUNT and not DigitalAccount.objects.filter(
            business=biz, ownership_status=OwnershipStatus.VERIFIED, expires_at__gt=timezone.now()).exists():
        reasons.append("NO_VERIFIED_ACCOUNT")
    return reasons


def current_for_owner(user, business_id):
    biz = member_business(user, business_id)
    obj = ActivityID.objects.filter(business=biz).first()
    return biz, obj, (eligibility(Business.objects.select_related("owner_person").get(pk=biz.pk)) if obj is None else [])


def issue(user, business_id, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    now = timezone.now()
    try:
        with transaction.atomic():
            member = member_business(user, business_id, manage=True)
            biz = Business.objects.select_for_update().select_related("owner_person").get(pk=member.pk)
            if ActivityID.objects.filter(business=biz).exists():
                raise DomainError("ALREADY_ISSUED", "برای این کسب‌وکار قبلاً شناسه صادر شده است؛ از تمدید استفاده کنید.", 409)
            reasons = eligibility(biz)
            if reasons:
                raise DomainError("NOT_ELIGIBLE", "شرایط صدور شناسه کامل نیست: " + "، ".join(reasons), 409)
            obj = ActivityID.objects.create(
                public_identifier=generate_identifier(), business=biz, issued_at=now, last_reviewed_at=now,
                expires_at=now + timedelta(days=settings.ACTIVITY_ID_TTL_DAYS))
            StatusHistory.objects.create(entity_type="activity_id", entity_id=str(obj.id), from_status="", to_status=AS.ACTIVE,
                                         reason="صدور شناسه پس از احراز شرایط", actor_id=user.id)
            audit.record("activity_id.issued", actor_id=user.id, entity_type="activity_id", entity_id=obj.id, **ctx)
    except IntegrityError:
        raise DomainError("ISSUE_CONFLICT", "صدور شناسه ناموفق بود؛ دوباره تلاش کنید.", 409)
    return obj


def renew(user, business_id, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    now = timezone.now()
    with transaction.atomic():
        member = member_business(user, business_id, manage=True)
        biz = Business.objects.select_related("owner_person").get(pk=member.pk)
        obj = ActivityID.objects.select_for_update().filter(business=biz).first()
        if obj is None:
            raise DomainError("NOT_ISSUED", "هنوز شناسه‌ای صادر نشده است.", 409)
        if obj.status not in (AS.ACTIVE, AS.EXPIRED):
            raise DomainError("NOT_ALLOWED", "در این وضعیت امکان تمدید وجود ندارد؛ با پشتیبانی تماس بگیرید.", 409)
        reasons = eligibility(biz)
        if reasons:
            raise DomainError("NOT_ELIGIBLE", "شرایط تمدید کامل نیست: " + "، ".join(reasons), 409)
        if obj.status == AS.EXPIRED:
            transition(obj, AS.ACTIVE, allowed=ACTIVITY_TRANSITIONS, reason="تمدید توسط مالک", actor_id=user.id,
                       entity_type="activity_id", **ctx)
        obj.expires_at, obj.last_reviewed_at = now + timedelta(days=settings.ACTIVITY_ID_TTL_DAYS), now
        obj.save()
        audit.record("activity_id.renewed", actor_id=user.id, entity_type="activity_id", entity_id=obj.id, **ctx)
    return obj


def change_status(actor, identifier, to_status, reason, scope="", *, decision_ref=None, ip=None, correlation_id=""):
    """تغییر وضعیت توسط کارشناس: دلیل، عامل و محدوده اثر اجباری و ثبت‌شده."""
    ctx = {"ip": ip, "correlation_id": correlation_id}
    ident = parse_identifier(identifier)
    if ident is None:
        raise NOT_FOUND
    if to_status not in (AS.ACTIVE, AS.SUSPENDED, AS.REVOKED):
        raise DomainError("INVALID_STATUS", "وضعیت نامعتبر است.", 400)
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "دلیل تصمیم (حداقل ۱۰ نویسه) الزامی است.", 400)
    if to_status == AS.SUSPENDED and len((scope or "").strip()) < 3:
        raise DomainError("SCOPE_REQUIRED", "برای تعلیق، محدوده اثر الزامی است.", 400)
    now = timezone.now()
    with transaction.atomic():
        obj = ActivityID.objects.select_for_update(of=("self",)).select_related("business").filter(public_identifier=ident).first()
        if obj is None:
            raise NOT_FOUND
        transition(obj, to_status, allowed=ACTIVITY_TRANSITIONS, reason=reason, actor_id=actor.id, entity_type="activity_id",
                   decision_ref=decision_ref or f"staff:{actor.id}", **ctx)
        obj.status_scope = scope.strip() if to_status == AS.SUSPENDED else ""
        if to_status == AS.REVOKED:
            obj.revoked_at = now
        obj.last_reviewed_at = now
        obj.save()
        notify_business(obj.business_id, "ACTIVITY_STATUS_CHANGED", {"identifier": obj.public_identifier, "status": to_status})
    return obj


def expire_due():
    now = timezone.now()
    count = 0
    for obj in ActivityID.objects.filter(status=AS.ACTIVE, expires_at__lte=now):
        with transaction.atomic():
            locked = ActivityID.objects.select_for_update().get(pk=obj.pk)
            if locked.status == AS.ACTIVE and locked.expires_at <= now:
                transition(locked, AS.EXPIRED, allowed=ACTIVITY_TRANSITIONS, reason="انقضای مهلت اعتبار شناسه", actor_id=None,
                           entity_type="activity_id")
                locked.save()
                notify_business(locked.business_id, "ACTIVITY_STATUS_CHANGED", {"identifier": locked.public_identifier, "status": "EXPIRED"})
                count += 1
    return count
