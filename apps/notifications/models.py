from django.db import models

from apps.accounts.models import User


class Notification(models.Model):
    """اعلان درون‌برنامه‌ای. متن در زمان نمایش از روی type و params ساخته می‌شود؛ params نباید داده شخصی داشته باشد."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    type = models.CharField(max_length=48)
    params = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications"
        indexes = [models.Index(fields=["user", "read_at", "created_at"])]
