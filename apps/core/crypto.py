"""رمزنگاری سطح فیلد و فایل (AES-256-GCM) + شاخص کور HMAC برای جست‌وجو/یکتایی بدون ذخیره متن ساده."""
import base64
import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _load_keys():
    items = [i.strip() for i in settings.FIELD_ENCRYPTION_KEYS.split(",") if i.strip()]
    keys = {}
    for item in items:
        kid, _, b64 = item.partition(":")
        raw = base64.b64decode(b64)
        if not kid or len(raw) != 32:
            raise ImproperlyConfigured("FIELD_ENCRYPTION_KEYS باید به شکل kid:base64(32 بایت) باشد.")
        keys[kid] = raw
    if not keys:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEYS خالی است.")
    return items[0].partition(":")[0], keys


def encrypt_bytes(data: bytes, aad: bytes = b"") -> bytes:
    active, keys = _load_keys()
    nonce = os.urandom(12)
    return active.encode() + b":" + nonce + AESGCM(keys[active]).encrypt(nonce, data, aad)


def decrypt_bytes(blob: bytes, aad: bytes = b"") -> bytes:
    _, keys = _load_keys()
    kid, _, rest = blob.partition(b":")
    key = keys.get(kid.decode())
    if key is None:
        raise ValueError("unknown key id")
    return AESGCM(key).decrypt(rest[:12], rest[12:], aad)


def encrypt_text(text: str, aad: str) -> str:
    return base64.urlsafe_b64encode(encrypt_bytes(text.encode("utf-8"), aad.encode())).decode()


def decrypt_text(token: str, aad: str) -> str:
    return decrypt_bytes(base64.urlsafe_b64decode(token.encode()), aad.encode()).decode("utf-8")


def active_key_id() -> str:
    return _load_keys()[0]


def key_id_of_text(token: str) -> str:
    return base64.urlsafe_b64decode(token.encode()).partition(b":")[0].decode()


def key_id_of_bytes(blob: bytes) -> str:
    return blob.partition(b":")[0].decode()


def reencrypt_text(token: str, aad: str) -> str:
    return encrypt_text(decrypt_text(token, aad), aad)


def blind_index(value: str, purpose: str) -> str:
    key = settings.NATIONAL_ID_HASH_KEY.encode()
    return hmac.new(key, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()
