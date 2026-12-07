import hashlib
import ipaddress
import json
from datetime import timezone as dt_timezone

from django.db import connection, transaction
from django.utils import timezone

from .models import AuditLog

GENESIS_HASH = "0" * 64
_LOCK_ID = 727301  # قفل مشاوره‌ای برای سریال‌سازی افزودن به زنجیره
_SENSITIVE_KEYS = {"password", "code", "otp", "token", "secret", "refresh", "access", "national_id", "authorization"}


def _norm_ip(ip):
    try:
        return ipaddress.ip_address(str(ip)).compressed if ip else None
    except ValueError:
        return None


def _scrub(metadata):
    clean = {}
    for key, value in (metadata or {}).items():
        clean[key] = "[REDACTED]" if key.lower() in _SENSITIVE_KEYS else value
    return clean


def _digest(prev_hash, fields):
    payload = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256((prev_hash + payload).encode("utf-8")).hexdigest()


def _fields(actor_id, action, entity_type, entity_id, ip, correlation_id, metadata, created_at):
    return {
        "actor_id": str(actor_id) if actor_id else None,
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "ip": ip,
        "correlation_id": correlation_id,
        "metadata": metadata,
        "created_at": created_at.astimezone(dt_timezone.utc).isoformat(),
    }


def record(action, *, actor_id=None, entity_type="", entity_id="", ip=None, correlation_id="", metadata=None):
    """یک رویداد را به زنجیره می‌افزاید. هرگز راز (کد، رمز، توکن) را در metadata نگذارید؛ کلیدهای شناخته‌شده پاک می‌شوند."""
    metadata = _scrub(metadata)
    ip = _norm_ip(ip)
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_LOCK_ID])
        prev = AuditLog.objects.order_by("-id").values_list("hash", flat=True).first() or GENESIS_HASH
        created_at = timezone.now()
        digest = _digest(prev, _fields(actor_id, action, entity_type, entity_id, ip, correlation_id, metadata, created_at))
        return AuditLog.objects.create(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            ip=ip,
            correlation_id=correlation_id,
            metadata=metadata,
            prev_hash=prev,
            hash=digest,
            created_at=created_at,
        )


def verify_chain():
    """سلامت کل زنجیره را بررسی می‌کند. خروجی: (True, None) یا (False, id اولین رکورد مشکوک)."""
    prev = GENESIS_HASH
    for row in AuditLog.objects.order_by("id").iterator():
        expected = _digest(
            prev,
            _fields(row.actor_id, row.action, row.entity_type, row.entity_id, row.ip, row.correlation_id, row.metadata, row.created_at),
        )
        if row.prev_hash != prev or row.hash != expected:
            return False, row.id
        prev = row.hash
    return True, None
