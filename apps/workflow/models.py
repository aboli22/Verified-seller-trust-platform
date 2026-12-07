from django.db import models

from apps.audit.models import AppendOnlyQuerySet


class StatusHistory(models.Model):
    """تاریخچه تغییر وضعیت هر موجودیت: دلیل، عامل و مرجع تصمیم اجباری است. فقط قابل درج."""

    id = models.BigAutoField(primary_key=True)
    entity_type = models.CharField(max_length=64)
    entity_id = models.CharField(max_length=64)
    from_status = models.CharField(max_length=32, blank=True)
    to_status = models.CharField(max_length=32)
    reason = models.TextField()
    actor_id = models.UUIDField(null=True, blank=True)
    decision_ref = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        db_table = "status_history"
        ordering = ["id"]
        indexes = [models.Index(fields=["entity_type", "entity_id", "created_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("status_history فقط قابل درج است.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("status_history فقط قابل درج است.")
