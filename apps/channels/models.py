import secrets
import uuid

from django.db import models
from django.db.models import Q

from apps.accounts.models import User
from apps.business.models import Business


class Platform(models.TextChoices):
    INSTAGRAM = "INSTAGRAM", "اینستاگرام"
    TELEGRAM = "TELEGRAM", "تلگرام"
    EITAA = "EITAA", "ایتا"
    BALE = "BALE", "بله"
    RUBIKA = "RUBIKA", "روبیکا"
    DIVAR = "DIVAR", "دیوار"
    WEBSITE = "WEBSITE", "وب‌سایت"
    OTHER = "OTHER", "سایر"


class OwnershipStatus(models.TextChoices):
    UNVERIFIED = "UNVERIFIED", "تأییدنشده"
    PENDING_REVIEW = "PENDING_REVIEW", "در انتظار بررسی کارشناس"
    VERIFIED = "VERIFIED", "تأییدشده"
    FAILED = "FAILED", "ناموفق"
    EXPIRED = "EXPIRED", "منقضی"
    DISPUTED = "DISPUTED", "در اختلاف"
    REVOKED = "REVOKED", "لغوشده"


def _public_token():
    return secrets.token_urlsafe(12)


class DigitalAccount(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.PROTECT, related_name="digital_accounts")
    platform = models.CharField(max_length=16, choices=Platform.choices)
    handle = models.CharField(max_length=253)  # نرمال‌شده (کوچک، بدون @)
    ownership_status = models.CharField(max_length=16, choices=OwnershipStatus.choices, default=OwnershipStatus.UNVERIFIED)
    verification_method = models.CharField(max_length=16, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    public_token = models.CharField(max_length=32, unique=True, default=_public_token)  # لینک اختصاصی همین صفحه
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "digital_accounts"
        constraints = [
            # هر صفحه در هر لحظه فقط برای یک کسب‌وکار «تأییدشده» می‌تواند باشد
            models.UniqueConstraint(fields=["platform", "handle"], name="uniq_verified_handle",
                                    condition=Q(ownership_status="VERIFIED")),
            models.UniqueConstraint(fields=["business", "platform", "handle"], name="uniq_business_handle"),
        ]
        indexes = [models.Index(fields=["platform", "handle"])]


class ChallengeMethod(models.TextChoices):
    BIO_CODE = "BIO_CODE", "کد در بیو"
    DNS_TXT = "DNS_TXT", "رکورد DNS"


class ChallengeState(models.TextChoices):
    ISSUED = "ISSUED", "صادرشده"
    SUBMITTED = "SUBMITTED", "ارسال برای بررسی"
    PASSED = "PASSED", "موفق"
    FAILED = "FAILED", "ناموفق"
    EXPIRED = "EXPIRED", "منقضی"


class DigitalAccountChallenge(models.Model):
    """کد تأیید مالکیت. این کد عمداً عمومی است (در بیو یا DNS درج می‌شود) و راز محسوب نمی‌شود."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(DigitalAccount, on_delete=models.CASCADE, related_name="challenges")
    method = models.CharField(max_length=16, choices=ChallengeMethod.choices)
    token = models.CharField(max_length=32)
    state = models.CharField(max_length=16, choices=ChallengeState.choices, default=ChallengeState.ISSUED)
    checks = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decision_note = models.TextField(blank=True)

    class Meta:
        db_table = "digital_account_challenges"
        indexes = [models.Index(fields=["state", "submitted_at"])]


class DisputeStatus(models.TextChoices):
    OPEN = "OPEN", "باز"
    DECIDED = "DECIDED", "تصمیم‌گرفته‌شده"


class OwnershipDispute(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    claimant_account = models.ForeignKey(DigitalAccount, on_delete=models.PROTECT, related_name="disputes_as_claimant")
    existing_account = models.ForeignKey(DigitalAccount, on_delete=models.PROTECT, related_name="disputes_as_existing")
    status = models.CharField(max_length=8, choices=DisputeStatus.choices, default=DisputeStatus.OPEN)
    claimant_proof_passed = models.BooleanField(default=False)
    existing_response = models.TextField(blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    decision = models.CharField(max_length=16, blank=True)  # CLAIMANT_WINS / EXISTING_WINS / WITHDRAWN
    decision_reason = models.TextField(blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    opened_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ownership_disputes"
        constraints = [
            models.UniqueConstraint(fields=["claimant_account"], name="one_open_dispute_per_claimant",
                                    condition=Q(status="OPEN")),
        ]
