"""ساخت پاسخ عمومی. فقط فیلدهای فهرست سفید خروجی می‌شوند؛ هیچ داده هویتی محرمانه‌ای از اینجا رد نمی‌شود."""
import io

from django.conf import settings
from django.utils import timezone

from apps.business.services import public_contact
from apps.channels.handles import canonical_url
from apps.channels.models import DigitalAccount, OwnershipStatus
from apps.identity.models import VStatus

from .models import ActivityID, ActivityStatus as AS

DISCLAIMER = ("هویت دارنده این فعالیت طبق فرایند اعلام‌شده سامانه بررسی شده است. وضعیت مالکیت حساب‌های نمایش‌داده‌شده مطابق "
              "اطلاعات درج‌شده تأیید شده است. این تأیید به‌معنی تضمین معامله، کیفیت کالا یا عدم تخلف در آینده نیست.")
MESSAGES = {
    AS.ACTIVE: "شناسه معتبر و فعال است.",
    AS.SUSPENDED: "اعتبار این شناسه به‌طور موقت تعلیق شده است. تا روشن‌شدن وضعیت، با احتیاط عمل کنید.",
    AS.REVOKED: "این شناسه لغو شده است و دیگر معتبر نیست.",
    AS.EXPIRED: "مهلت اعتبار این شناسه به پایان رسیده است.",
}


def effective_status(obj, now=None):
    now = now or timezone.now()
    return AS.EXPIRED if obj.status == AS.ACTIVE and obj.expires_at <= now else obj.status


def _verified_accounts(biz, now):
    return list(DigitalAccount.objects.filter(business=biz, ownership_status=OwnershipStatus.VERIFIED, expires_at__gt=now)
                .order_by("platform", "handle"))


def public_payload(obj):
    now = timezone.now()
    biz = obj.business
    status = effective_status(obj, now)
    data = {
        "identifier": obj.public_identifier,
        "status": status,
        "status_message": MESSAGES[status],
        "business_name": biz.name,
        "business_type": biz.business_type,
        "owner_display_name": biz.owner_person.display_name,
        "issued_at": obj.issued_at,
        "expires_at": obj.expires_at,
        "last_reviewed_at": obj.last_reviewed_at,
        "verification_status": biz.owner_person.verification_status,
        "verification_scope": ["identity", "account_ownership"],
        "transaction_guarantee": False,
        "disclaimer": DISCLAIMER,
        "verified_accounts": [],
        "contact": {},
    }
    if status == AS.ACTIVE:
        accounts = _verified_accounts(biz, now)
        data["verified_accounts"] = [
            {"platform": a.platform, "handle": a.handle, "url": canonical_url(a.platform, a.handle),
             "ownership_status": "VERIFIED", "verified_at": a.verified_at,
             "account_link": f"{settings.PUBLIC_BASE_URL}/a/{a.public_token}"} for a in accounts]
        data["contact"] = public_contact(biz)
        data["trust_level"] = 1 + (biz.owner_person.verification_status == VStatus.VERIFIED) + bool(accounts)
    return data


def lookup(identifier):
    return ActivityID.objects.select_related("business__owner_person").prefetch_related("business__disclosures").filter(
        public_identifier=identifier).first()


def account_link_payload(token):
    now = timezone.now()
    acc = (DigitalAccount.objects.select_related("business__owner_person")
           .filter(public_token=token, ownership_status=OwnershipStatus.VERIFIED, expires_at__gt=now).first())
    if acc is None:
        return None
    obj = ActivityID.objects.filter(business=acc.business).first()
    if obj is None or effective_status(obj, now) != AS.ACTIVE:
        return None
    return {
        "platform": acc.platform, "handle": acc.handle, "url": canonical_url(acc.platform, acc.handle),
        "identifier": obj.public_identifier, "business_name": acc.business.name, "verified_at": acc.verified_at,
        "valid_for_this_account_only": True,
        "notice": "این تأیید فقط برای همین صفحه معتبر است. اگر نام صفحه‌ای که در آن هستید با نام بالا یکی نیست، آن صفحه را جعلی بدانید.",
        "disclaimer": DISCLAIMER,
    }


def qr_svg(identifier: str) -> bytes:
    import segno

    qr = segno.make(f"{settings.PUBLIC_BASE_URL}/v/{identifier}", error="m", micro=False)
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=6, border=2)
    return buf.getvalue()
