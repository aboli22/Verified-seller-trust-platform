"""TOTP طبق RFC 6238 (SHA-1، ۶ رقم، ۳۰ ثانیه) بدون وابستگی خارجی."""
import base64
import hashlib
import hmac
import os
import struct
import time
from urllib.parse import quote

STEP_SECONDS = 30


def generate_secret() -> str:
    return base64.b32encode(os.urandom(20)).decode().rstrip("=")


def _hotp(secret_b32: str, counter: int, digits: int = 6) -> str:
    key = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return f"{value:0{digits}d}"


def code_for(secret_b32: str, at=None) -> str:
    return _hotp(secret_b32, int((time.time() if at is None else at) // STEP_SECONDS))


def verify(secret_b32: str, code: str, *, last_used_step: int = 0, window: int = 1, at=None):
    """گام (step) معتبر را برمی‌گرداند یا None. گام‌های ≤ آخرین گام استفاده‌شده رد می‌شوند (ضد بازپخش)."""
    current = int((time.time() if at is None else at) // STEP_SECONDS)
    for delta in range(-window, window + 1):
        step = current + delta
        if step > last_used_step and hmac.compare_digest(_hotp(secret_b32, step), code):
            return step
    return None


def provisioning_uri(secret_b32: str, account: str, issuer: str = "DCITP") -> str:
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret_b32}&issuer={quote(issuer)}&digits=6&period=30"
