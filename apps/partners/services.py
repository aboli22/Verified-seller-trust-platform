import hashlib
import hmac
import ipaddress
import re
import secrets
import time
from datetime import timedelta

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.audit import services as audit
from apps.core.exceptions import DomainError
from apps.workflow.services import transition

from .models import SCOPES, ApiClient, ApiUsageDaily, ClientStatus as CST

KEY_RE = re.compile(r"^dcitp_([0-9a-f]{8})\.([A-Za-z0-9_-]{43})$")
NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)
CLIENT_TRANSITIONS = {CST.ACTIVE: (CST.SUSPENDED, CST.REVOKED), CST.SUSPENDED: (CST.ACTIVE, CST.REVOKED)}
_DUMMY_HASH = hashlib.sha256(b"dcitp-dummy").hexdigest()


def _minute():
    return int(time.time() // 60)


def _new_key():
    prefix = secrets.token_hex(4)
    full = f"dcitp_{prefix}.{secrets.token_urlsafe(32)}"
    return prefix, full, hashlib.sha256(full.encode()).hexdigest()


def _validate(name, scopes, rate, ips):
    name = (name or "").strip()
    if not (3 <= len(name) <= 120):
        raise DomainError("INVALID_NAME", "نام سامانه باید بین ۳ تا ۱۲۰ نویسه باشد.", 400)
    if not scopes or any(s not in SCOPES for s in scopes):
        raise DomainError("INVALID_SCOPE", "دسترسی‌های درخواستی نامعتبر است.", 400)
    if not (1 <= int(rate) <= 600):
        raise DomainError("INVALID_RATE", "سقف درخواست در دقیقه باید بین ۱ تا ۶۰۰ باشد.", 400)
    clean = []
    for item in ips or []:
        try:
            clean.append(str(ipaddress.ip_network(item.strip(), strict=False)))
        except ValueError:
            raise DomainError("INVALID_IP", f"آدرس IP نامعتبر: {item}", 400)
    return name, sorted(set(scopes)), int(rate), clean


def create_client(admin, name, scopes, rate, allowed_ips=(), expires_in_days=None, *, ip=None, correlation_id=""):
    name, scopes, rate, ips = _validate(name, scopes, rate, allowed_ips)
    if ApiClient.objects.filter(client_name=name).exists():
        raise DomainError("NAME_EXISTS", "سامانه‌ای با این نام وجود دارد.", 409)
    for _ in range(5):
        prefix, key, digest = _new_key()
        if not ApiClient.objects.filter(key_prefix=prefix).exists():
            break
    expires = timezone.now() + timedelta(days=int(expires_in_days)) if expires_in_days else None
    try:
        with transaction.atomic():
            client = ApiClient.objects.create(client_name=name, key_prefix=prefix, key_hash=digest, scopes=scopes,
                                              rate_limit_per_min=rate, allowed_ips=ips, created_by=admin, expires_at=expires)
            audit.record("api_client.created", actor_id=admin.id, entity_type="api_client", entity_id=client.id, ip=ip,
                         correlation_id=correlation_id, metadata={"name": name, "scopes": scopes, "rate": rate})
    except IntegrityError:
        raise DomainError("NAME_EXISTS", "سامانه‌ای با این نام وجود دارد.", 409)
    return client, key


def _locked(client_id):
    c = ApiClient.objects.select_for_update().filter(pk=client_id).first()
    if c is None:
        raise NOT_FOUND
    return c


def rotate_key(admin, client_id, *, ip=None, correlation_id=""):
    with transaction.atomic():
        c = _locked(client_id)
        if c.client_status == CST.REVOKED:
            raise DomainError("NOT_ALLOWED", "کلید سامانه ابطال‌شده قابل چرخش نیست.", 409)
        for _ in range(5):
            prefix, key, digest = _new_key()
            if not ApiClient.objects.filter(key_prefix=prefix).exists():
                break
        c.key_prefix, c.key_hash = prefix, digest
        c.save(update_fields=["key_prefix", "key_hash"])
        audit.record("api_client.key_rotated", actor_id=admin.id, entity_type="api_client", entity_id=c.id, ip=ip, correlation_id=correlation_id)
    return c, key


def change_status(admin, client_id, to_status, reason, *, ip=None, correlation_id=""):
    if to_status not in (CST.ACTIVE, CST.SUSPENDED, CST.REVOKED):
        raise DomainError("INVALID_STATUS", "وضعیت نامعتبر است.", 400)
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "ثبت دلیل (حداقل ۱۰ نویسه) الزامی است.", 400)
    with transaction.atomic():
        c = _locked(client_id)
        transition(c, to_status, allowed=CLIENT_TRANSITIONS, reason=reason, actor_id=admin.id, entity_type="api_client",
                   field="client_status", ip=ip, correlation_id=correlation_id)
        if to_status == CST.REVOKED:
            c.revoked_at = timezone.now()
        c.save()
    return c


# ---------- احراز و محدودیت ----------
def _ip_allowed(ip, networks):
    try:
        addr = ipaddress.ip_address(ip)
    except (ValueError, TypeError):
        return False
    return any(addr in ipaddress.ip_network(n) for n in networks)


def authenticate_key(raw, ip):
    """کلید معتبر => ApiClient، در غیر این صورت None (بدون تمایز علت؛ جلوگیری از افشای وضعیت)."""
    m = KEY_RE.match(raw or "")
    if not m:
        return None
    client = ApiClient.objects.filter(key_prefix=m.group(1)).first()
    digest = hashlib.sha256(raw.encode()).hexdigest()
    if not hmac.compare_digest(client.key_hash if client else _DUMMY_HASH, digest) or client is None:
        return None
    now = timezone.now()
    if client.client_status != CST.ACTIVE or client.revoked_at or (client.expires_at and client.expires_at <= now):
        return None
    if client.allowed_ips and not _ip_allowed(ip, client.allowed_ips):
        return None
    if client.last_used_at is None or (now - client.last_used_at).total_seconds() > 60:
        ApiClient.objects.filter(pk=client.pk).update(last_used_at=now)
    return client


def check_rate(client):
    """(مجاز؟، باقی‌مانده، ثانیه تا بازنشانی). شمارنده اتمیک در کش مشترک."""
    key = f"apirl:{client.pk}:{_minute()}"
    cache.add(key, 0, timeout=70)
    try:
        used = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=70)
        used = 1
    limit = client.rate_limit_per_min
    retry = max(1, 60 - int(time.time() % 60))
    return used <= limit, max(0, limit - used), retry


def record_usage(client, error):
    day = timezone.now().date()
    updated = ApiUsageDaily.objects.filter(client=client, day=day).update(calls=F("calls") + 1, errors=F("errors") + (1 if error else 0))
    if not updated:
        try:
            with transaction.atomic():
                ApiUsageDaily.objects.create(client=client, day=day, calls=1, errors=1 if error else 0)
        except IntegrityError:
            ApiUsageDaily.objects.filter(client=client, day=day).update(calls=F("calls") + 1, errors=F("errors") + (1 if error else 0))
