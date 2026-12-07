import uuid

from django.db import models

from apps.accounts.models import User

SCOPES = ("activity:read", "account:read")


class ClientStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "فعال"
    SUSPENDED = "SUSPENDED", "تعلیق‌شده"
    REVOKED = "REVOKED", "ابطال‌شده"


class ApiClient(models.Model):
    """سامانه همکار. کلید فقط یک بار هنگام ساخت نمایش داده می‌شود و تنها هش آن ذخیره می‌شود."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_name = models.CharField(max_length=120, unique=True)
    client_status = models.CharField(max_length=12, choices=ClientStatus.choices, default=ClientStatus.ACTIVE)
    key_prefix = models.CharField(max_length=8, unique=True)
    key_hash = models.CharField(max_length=64)
    scopes = models.JSONField(default=list)
    rate_limit_per_min = models.PositiveIntegerField(default=60)
    allowed_ips = models.JSONField(default=list, blank=True)  # خالی = بدون محدودیت IP
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "api_clients"


class ApiUsageDaily(models.Model):
    client = models.ForeignKey(ApiClient, on_delete=models.CASCADE, related_name="usage")
    day = models.DateField()
    calls = models.BigIntegerField(default=0)
    errors = models.BigIntegerField(default=0)

    class Meta:
        db_table = "api_usage_daily"
        constraints = [models.UniqueConstraint(fields=["client", "day"], name="uniq_client_day")]
