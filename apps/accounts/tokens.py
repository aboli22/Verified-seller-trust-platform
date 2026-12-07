import hashlib
import secrets
from datetime import timedelta

import jwt
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit

from .models import Session

ISSUER = "dcitp"


def _hash(raw: str) -> str:
    # توکن refresh ۳۸۴ بیت آنتروپی دارد؛ SHA-256 ساده کافی است.
    return hashlib.sha256(raw.encode()).hexdigest()


def make_access_token(user, session):
    now = timezone.now()
    payload = {
        "iss": ISSUER, "typ": "access", "sub": str(user.id), "sid": str(session.id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.ACCESS_TOKEN_TTL_SECONDS)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SIGNING_KEY, algorithm="HS256")


def issue_session(user, *, ip=None, user_agent="", correlation_id="", mfa=False):
    now = timezone.now()
    ttl = settings.STAFF_SESSION_TTL_SECONDS if mfa else settings.REFRESH_TOKEN_TTL_SECONDS
    raw = secrets.token_urlsafe(48)
    session = Session.objects.create(
        user=user, refresh_hash=_hash(raw), ip=ip, user_agent=(user_agent or "")[:255],
        created_at=now, last_used_at=now, expires_at=now + timedelta(seconds=ttl),
        mfa_verified_at=now if mfa else None,
    )
    audit.record("auth.staff.login.success" if mfa else "auth.login.success", actor_id=user.id, entity_type="session", entity_id=session.id, ip=ip,
                 correlation_id=correlation_id)
    return make_access_token(user, session), raw


def rotate_refresh(raw: str, *, ip=None, user_agent="", correlation_id=""):
    """چرخش توکن refresh با تشخیص استفاده مجدد: اگر توکن قدیمی دوباره بیاید کل نشست باطل می‌شود."""
    now = timezone.now()
    h = _hash(raw)
    with transaction.atomic():
        session = Session.objects.select_for_update().select_related("user").filter(refresh_hash=h).first()
        if session is None:
            stolen = Session.objects.select_for_update().filter(prev_refresh_hash=h, revoked_at__isnull=True).first()
            if stolen:
                stolen.revoked_at = now
                stolen.save(update_fields=["revoked_at"])
                audit.record("auth.refresh.reuse_detected", actor_id=stolen.user_id, entity_type="session",
                             entity_id=stolen.id, ip=ip, correlation_id=correlation_id)
            return None
        if session.revoked_at or session.expires_at <= now or not session.user.is_active:
            return None
        new_raw = secrets.token_urlsafe(48)
        session.prev_refresh_hash = h
        session.refresh_hash = _hash(new_raw)
        session.last_used_at = now
        session.ip = ip
        session.user_agent = (user_agent or "")[:255]
        session.save(update_fields=["prev_refresh_hash", "refresh_hash", "last_used_at", "ip", "user_agent"])
        return make_access_token(session.user, session), new_raw


def revoke_session(session, *, actor_id=None, ip=None, correlation_id=""):
    if session.revoked_at is None:
        session.revoked_at = timezone.now()
        session.save(update_fields=["revoked_at"])
        audit.record("auth.logout", actor_id=actor_id, entity_type="session", entity_id=session.id, ip=ip,
                     correlation_id=correlation_id)
