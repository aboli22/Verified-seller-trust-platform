from django.db import models


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, *args, **kwargs):
        raise RuntimeError("audit_logs فقط قابل درج است.")

    def delete(self):
        raise RuntimeError("audit_logs فقط قابل درج است.")

    def bulk_update(self, *args, **kwargs):
        raise RuntimeError("audit_logs فقط قابل درج است.")


class AuditLog(models.Model):
    """رویداد ممیزی با زنجیره هش. actor_id عمداً FK نیست تا حذف/ادغام کاربر ممیزی را تغییر ندهد."""

    id = models.BigAutoField(primary_key=True)
    actor_id = models.UUIDField(null=True, blank=True, db_index=True)
    action = models.CharField(max_length=64)
    entity_type = models.CharField(max_length=64, blank=True)
    entity_id = models.CharField(max_length=64, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    correlation_id = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField()

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        db_table = "audit_logs"
        ordering = ["id"]
        indexes = [models.Index(fields=["entity_type", "entity_id", "created_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("audit_logs فقط قابل درج است.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("audit_logs فقط قابل درج است.")
