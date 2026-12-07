import uuid

from django.db import models

from apps.accounts.models import User
from apps.audit.models import AppendOnlyQuerySet
from apps.business.models import Business
from apps.channels.models import DigitalAccount
from apps.identity.models import Document


class ComplaintStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "ثبت‌شده"
    TRIAGED = "TRIAGED", "ارزیابی‌شده"
    UNDER_INVESTIGATION = "UNDER_INVESTIGATION", "در حال رسیدگی"
    WAITING_FOR_EVIDENCE = "WAITING_FOR_EVIDENCE", "در انتظار مستندات"
    DECIDED = "DECIDED", "تصمیم‌گرفته‌شده"
    APPEALED = "APPEALED", "در اعتراض"
    CLOSED = "CLOSED", "بسته‌شده"


class Category(models.TextChoices):
    NON_DELIVERY = "NON_DELIVERY", "عدم تحویل کالا یا خدمت"
    FRAUD = "FRAUD", "کلاهبرداری"
    MISLEADING_AD = "MISLEADING_AD", "تبلیغ گمراه‌کننده"
    COPIED_CERTIFICATE = "COPIED_CERTIFICATE", "سوءاستفاده یا جعل گواهی"
    OTHER = "OTHER", "سایر"


class Complaint(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_number = models.CharField(max_length=20, unique=True)  # تصادفی و غیرقابل‌حدس
    reporter = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints_filed")
    reporter_contact_enc = models.TextField(blank=True)  # راه تماس اختیاری گزارش‌دهنده ناشناس؛ رمزنگاری‌شده
    target_business = models.ForeignKey(Business, null=True, blank=True, on_delete=models.PROTECT, related_name="complaints")
    target_account = models.ForeignKey(DigitalAccount, null=True, blank=True, on_delete=models.PROTECT, related_name="complaints")
    target_platform = models.CharField(max_length=16, blank=True)  # صفحه‌ای که در سامانه ثبت نیست
    target_handle = models.CharField(max_length=253, blank=True)
    category = models.CharField(max_length=24, choices=Category.choices)
    description = models.TextField()
    status = models.CharField(max_length=24, choices=ComplaintStatus.choices, default=ComplaintStatus.SUBMITTED)
    priority = models.CharField(max_length=8, default="NORMAL")
    assigned_to = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_complaints")
    outcome = models.CharField(max_length=24, blank=True)  # UPHELD / NOT_UPHELD / INSUFFICIENT_EVIDENCE / INVALID
    party_summary = models.TextField(blank=True)  # خلاصه تصمیم قابل نمایش برای طرف‌ها
    action_applied = models.CharField(max_length=12, blank=True)  # NONE / SUSPEND / REVOKE
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "complaints"
        indexes = [models.Index(fields=["status", "created_at"]), models.Index(fields=["target_business", "status"])]


class ComplaintEvidence(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="evidence")
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="complaint_evidence")
    submitted_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    party = models.CharField(max_length=8)  # REPORTER / TARGET
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "complaint_evidence"
        constraints = [models.UniqueConstraint(fields=["complaint", "document"], name="uniq_complaint_document")]


class Audience(models.TextChoices):
    INTERNAL = "INTERNAL", "داخلی"
    REPORTER = "REPORTER", "گزارش‌دهنده"
    TARGET = "TARGET", "طرف گزارش‌شده"
    ALL = "ALL", "همه طرف‌ها"


class CaseAction(models.Model):
    """رویدادهای پرونده (فقط درج). audience تعیین می‌کند هر طرف چه چیزی می‌بیند؛ یادداشت داخلی هیچ‌گاه به طرف‌ها نمی‌رسد."""

    id = models.BigAutoField(primary_key=True)
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="actions")
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_role = models.CharField(max_length=10)  # REPORTER / TARGET / STAFF / SYSTEM
    action_type = models.CharField(max_length=24)
    audience = models.CharField(max_length=10, choices=Audience.choices, default=Audience.INTERNAL)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        db_table = "case_actions"
        ordering = ["id"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("case_actions فقط قابل درج است.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("case_actions فقط قابل درج است.")


class Appeal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="appeals")
    filed_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    party = models.CharField(max_length=8)  # REPORTER / TARGET
    reason = models.TextField()
    status = models.CharField(max_length=8, default="OPEN")  # OPEN / DECIDED
    decision = models.CharField(max_length=8, blank=True)  # ACCEPT / REJECT
    decision_reason = models.TextField(blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    filed_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "appeals"
        constraints = [models.UniqueConstraint(fields=["complaint", "party"], name="one_appeal_per_party")]
