import uuid

from django.db import models

from apps.identity.models import Person


class BusinessType(models.TextChoices):
    SHOP = "SHOP", "فروشگاه"
    BLOGGER = "BLOGGER", "بلاگر و تولیدکننده محتوا"
    SERVICE = "SERVICE", "خدمات"
    OTHER = "OTHER", "سایر"


class Business(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    business_type = models.CharField(max_length=16, choices=BusinessType.choices)
    description = models.CharField(max_length=1000, blank=True)
    owner_person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="businesses")
    status = models.CharField(max_length=16, default="ACTIVE")  # ACTIVE / ARCHIVED (وضعیت رکورد، نه اعتبار شناسه)
    public_phone = models.CharField(max_length=20, blank=True)
    public_address = models.CharField(max_length=300, blank=True)  # نشانی محل کسب‌وکار، نه منزل
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "businesses"


class MemberRole(models.TextChoices):
    OWNER = "OWNER", "مالک"
    MANAGER = "MANAGER", "مدیر"
    EDITOR = "EDITOR", "ویراستار"


class BusinessMember(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="members")
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="memberships")
    member_role = models.CharField(max_length=16, choices=MemberRole.choices)
    membership_status = models.CharField(max_length=16, default="ACTIVE")

    class Meta:
        db_table = "business_members"
        constraints = [models.UniqueConstraint(fields=["business", "person"], name="uniq_business_member")]


class DisclosureField(models.TextChoices):
    PHONE = "PHONE", "شماره تماس"
    ADDRESS = "ADDRESS", "نشانی"


class PublicDisclosure(models.Model):
    """رضایت صریح مالک برای نمایش عمومی فیلدهای حساس؛ هر زمان قابل پس‌گرفتن."""

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="disclosures")
    field_code = models.CharField(max_length=16, choices=DisclosureField.choices)
    consent_given = models.BooleanField(default=False)
    consented_at = models.DateTimeField(null=True, blank=True)
    consented_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "public_disclosure_settings"
        constraints = [models.UniqueConstraint(fields=["business", "field_code"], name="uniq_disclosure_field")]
