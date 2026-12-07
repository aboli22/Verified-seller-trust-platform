import uuid

from django.db import models
from django.db.models import Q

from apps.accounts.models import User


class PersonType(models.TextChoices):
    NATURAL = "NATURAL", "حقیقی"
    LEGAL = "LEGAL", "حقوقی"


class VStatus(models.TextChoices):
    DRAFT = "DRAFT", "پیش‌نویس"
    PENDING_VERIFICATION = "PENDING_VERIFICATION", "در انتظار احراز"
    NEEDS_MORE_INFO = "NEEDS_MORE_INFO", "نیازمند اطلاعات تکمیلی"
    VERIFIED = "VERIFIED", "تأییدشده"
    REJECTED = "REJECTED", "ردشده"


class Person(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="person")
    person_type = models.CharField(max_length=8, choices=PersonType.choices)
    display_name = models.CharField(max_length=120)  # نام عمومی (نه لزوماً نام قانونی)
    verification_status = models.CharField(max_length=24, choices=VStatus.choices, default=VStatus.DRAFT)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "persons"


class PersonIdentityPrivate(models.Model):
    """اطلاعات هویتی محرمانه؛ همه فیلدها رمزنگاری سطح فیلد (AAD = شناسه شخص + نام فیلد)."""

    person = models.OneToOneField(Person, primary_key=True, on_delete=models.PROTECT, related_name="identity")
    legal_name_enc = models.TextField()
    national_id_enc = models.TextField()
    national_id_hash = models.CharField(max_length=64, unique=True)  # شاخص کور برای یکتایی بدون ذخیره متن ساده
    address_enc = models.TextField(blank=True)
    registration_no_enc = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "person_identity_private"


class DocumentKind(models.TextChoices):
    ID_CARD = "ID_CARD", "کارت شناسایی"
    FACE_MEDIA = "FACE_MEDIA", "عکس یا ویدیوی چهره"
    BUSINESS_LICENSE = "BUSINESS_LICENSE", "مجوز کسب‌وکار"
    AUTHORITY_LETTER = "AUTHORITY_LETTER", "مدرک نمایندگی"
    COMPLAINT_EVIDENCE = "COMPLAINT_EVIDENCE", "مستند شکایت"
    OTHER = "OTHER", "سایر"


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name="documents")
    kind = models.CharField(max_length=24, choices=DocumentKind.choices)
    storage_key = models.CharField(max_length=80, unique=True)  # تصادفی؛ هرگز در URL عمومی نیست
    sha256 = models.CharField(max_length=64)  # هش محتوای اصلی (برای صحت‌سنجی)
    mime = models.CharField(max_length=64)
    size = models.PositiveIntegerField()
    access_classification = models.CharField(max_length=16, default="CONFIDENTIAL")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    retention_until = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "documents"


class LivenessChallenge(models.Model):
    """کد تصادفی که کاربر باید در عکس/ویدیوی چهره نشان دهد (ضد استفاده از عکس دزدیده‌شده)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="liveness_challenges")
    code = models.CharField(max_length=8)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "liveness_challenges"


class VerificationRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="verification_requests")
    request_type = models.CharField(max_length=16, default="IDENTITY")
    status = models.CharField(max_length=24, choices=VStatus.choices, default=VStatus.PENDING_VERIFICATION)
    liveness_challenge = models.OneToOneField(LivenessChallenge, null=True, on_delete=models.PROTECT, related_name="request")
    assigned_reviewer = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_verifications")
    documents = models.ManyToManyField(Document, related_name="verification_requests")
    submitted_at = models.DateTimeField()
    decision_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True)  # برای کاربر قابل نمایش
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "verification_requests"
        constraints = [
            models.UniqueConstraint(
                fields=["person"], name="one_open_request_per_person",
                condition=Q(status__in=["PENDING_VERIFICATION", "NEEDS_MORE_INFO"]),
            )
        ]
        indexes = [models.Index(fields=["status", "submitted_at"])]
