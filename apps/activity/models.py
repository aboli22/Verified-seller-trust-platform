import uuid

from django.db import models

from apps.business.models import Business


class ActivityStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "فعال"
    SUSPENDED = "SUSPENDED", "تعلیق‌شده"
    REVOKED = "REVOKED", "لغوشده"
    EXPIRED = "EXPIRED", "منقضی‌شده"


class ActivityID(models.Model):
    """شناسه فعالیت. کلید داخلی (id) از شناسه عمومی (public_identifier) جداست و هرگز با هم یکی نمی‌شوند."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    public_identifier = models.CharField(max_length=32, unique=True)
    business = models.ForeignKey(Business, on_delete=models.PROTECT, related_name="activity_ids")
    status = models.CharField(max_length=12, choices=ActivityStatus.choices, default=ActivityStatus.ACTIVE)
    issued_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    status_scope = models.CharField(max_length=200, blank=True)  # محدوده اثر تعلیق
    last_reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "activity_ids"
        constraints = [
            # شناسه یک کسب‌وکار هرگز عوض نمی‌شود؛ تمدید همان شناسه را زنده می‌کند
            models.UniqueConstraint(fields=["business"], name="one_activity_id_per_business"),
        ]
