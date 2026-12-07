import re

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, RoleCode, UserRole
from apps.audit import services as audit
from apps.core.exceptions import DomainError
from apps.identity.models import Person, VStatus

from .models import Business, BusinessMember, BusinessType, DisclosureField, MemberRole, PublicDisclosure

NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)
MANAGE_ROLES = (MemberRole.OWNER, MemberRole.MANAGER)
_PHONE_RE = re.compile(r"^\+?\d{8,15}$")


def member_business(user, business_id, *, manage=False):
    """کسب‌وکار را فقط برای عضو فعال برمی‌گرداند؛ غیرعضو 404 می‌گیرد (عدم افشای وجود رکورد)."""
    person = Person.objects.filter(user=user).first()
    membership = None
    if person:
        membership = BusinessMember.objects.select_related("business").filter(
            business_id=business_id, person=person, membership_status="ACTIVE").first()
    if membership is None:
        raise NOT_FOUND
    if manage and membership.member_role not in MANAGE_ROLES:
        raise DomainError("FORBIDDEN", "دسترسی مجاز نیست.", 403)
    return membership.business


def _clean_phone(value):
    value = (value or "").strip().replace(" ", "").replace("-", "")
    if value and not _PHONE_RE.match(value):
        raise DomainError("INVALID_PHONE", "شماره تماس معتبر نیست.", 400)
    return value


def create_business(user, *, name, business_type, description="", public_phone="", public_address="", ip=None, correlation_id=""):
    person = Person.objects.filter(user=user).first()
    if person is None or person.verification_status != VStatus.VERIFIED:
        raise DomainError("PERSON_NOT_VERIFIED", "ثبت کسب‌وکار پس از تأیید هویت ممکن است.", 403)
    if business_type not in BusinessType.values:
        raise DomainError("INVALID_TYPE", "نوع فعالیت نامعتبر است.", 400)
    phone = _clean_phone(public_phone)
    with transaction.atomic():
        if Business.objects.filter(owner_person=person).count() >= settings.MAX_BUSINESSES_PER_PERSON:
            raise DomainError("QUOTA_EXCEEDED", "سقف تعداد کسب‌وکار پر شده است.", 409)
        biz = Business.objects.create(name=name.strip(), business_type=business_type, description=description.strip(),
                                      owner_person=person, public_phone=phone, public_address=public_address.strip())
        BusinessMember.objects.create(business=biz, person=person, member_role=MemberRole.OWNER)
        for code in DisclosureField.values:
            PublicDisclosure.objects.create(business=biz, field_code=code)
        role, _ = Role.objects.get_or_create(code=RoleCode.OWNER, defaults={"name": "مالک کسب‌وکار"})
        UserRole.objects.get_or_create(user=user, role=role)
        audit.record("business.created", actor_id=user.id, entity_type="business", entity_id=biz.id, ip=ip, correlation_id=correlation_id)
    return biz


def update_business(user, business_id, changes, *, ip=None, correlation_id=""):
    with transaction.atomic():
        biz = member_business(user, business_id, manage=True)
        biz = Business.objects.select_for_update().get(pk=biz.pk)
        locked_fields = {"name", "business_type"} & set(changes)
        if locked_fields and biz.activity_ids.exists():
            raise DomainError("CHANGE_REQUIRES_REVIEW", "پس از صدور شناسه، تغییر نام یا نوع فعالیت نیازمند بررسی مجدد است.", 409)
        if "public_phone" in changes:
            changes["public_phone"] = _clean_phone(changes["public_phone"])
        for field, value in changes.items():
            setattr(biz, field, value.strip() if isinstance(value, str) else value)
        biz.save()
        audit.record("business.updated", actor_id=user.id, entity_type="business", entity_id=biz.id, ip=ip,
                     correlation_id=correlation_id, metadata={"fields": sorted(changes)})
    return biz


def set_disclosure(user, business_id, field_code, consent, *, ip=None, correlation_id=""):
    if field_code not in DisclosureField.values:
        raise DomainError("INVALID_FIELD", "فیلد نامعتبر است.", 400)
    with transaction.atomic():
        biz = member_business(user, business_id, manage=True)
        if biz.owner_person.user_id != user.id:
            raise DomainError("FORBIDDEN", "فقط مالک می‌تواند رضایت نمایش را تغییر دهد.", 403)
        row, _ = PublicDisclosure.objects.get_or_create(business=biz, field_code=field_code)
        row.consent_given = bool(consent)
        row.consented_at = timezone.now() if consent else None
        row.consented_by = user if consent else None
        row.save()
        audit.record("business.disclosure_changed", actor_id=user.id, entity_type="business", entity_id=biz.id, ip=ip,
                     correlation_id=correlation_id, metadata={"field": field_code, "consent": bool(consent)})
    return row


def public_contact(biz):
    """منطق نمایش عمومی: نشانی فروشگاه/خدمات به‌طور پیش‌فرض؛ شماره و سایر موارد فقط با رضایت صریح."""
    consent = {d.field_code: d.consent_given for d in biz.disclosures.all()}
    out = {}
    if biz.public_address and (biz.business_type in (BusinessType.SHOP, BusinessType.SERVICE) or consent.get(DisclosureField.ADDRESS)):
        out["address"] = biz.public_address
    if biz.public_phone and consent.get(DisclosureField.PHONE):
        out["phone"] = biz.public_phone
    return out
