"""کپچای اثبات کار (Proof-of-Work) خودمیزبان؛ بدون سرویس خارجی.
سرور یک چالش امضاشده (HMAC) می‌دهد؛ مرورگر باید nonce ای بیابد که SHA-256("salt:nonce") دست‌کم `bits` بیت صفر ابتدایی داشته باشد.
این سازوکار هزینه ارسال انبوه را بالا می‌برد (آزمون انسان نیست) و با محدودیت نرخ ترکیب می‌شود. هر حل فقط یک بار پذیرفته می‌شود."""
import hashlib
import hmac
import os
import time

MAX_NONCE = 2 ** 48


def _sig(key: str, salt: str, bits: int, exp: int) -> str:
    return hmac.new(key.encode(), f"{salt}|{bits}|{exp}".encode(), hashlib.sha256).hexdigest()


def create_challenge(key: str, bits: int, ttl: int = 300, now=None) -> dict:
    exp = int((time.time() if now is None else now) + ttl)
    salt = os.urandom(16).hex()
    return {"salt": salt, "bits": int(bits), "exp": exp, "sig": _sig(key, salt, int(bits), exp)}


def leading_zero_bits(digest: bytes) -> int:
    count = 0
    for byte in digest:
        if byte == 0:
            count += 8
            continue
        count += 8 - byte.bit_length()
        break
    return count


def check_solution(key: str, sol, min_bits: int, now=None) -> bool:
    """بررسی امضا، انقضا و درستی nonce (بدون جلوگیری از بازپخش؛ آن در verify_once است)."""
    try:
        salt, bits, exp, sig, nonce = sol["salt"], int(sol["bits"]), int(sol["exp"]), sol["sig"], int(sol["nonce"])
    except (KeyError, TypeError, ValueError):
        return False
    if not (isinstance(salt, str) and isinstance(sig, str) and len(salt) == 32 and 0 <= nonce < MAX_NONCE):
        return False
    if not hmac.compare_digest(sig, _sig(key, salt, bits, exp)):
        return False
    if bits < min_bits or exp <= (time.time() if now is None else now):
        return False
    digest = hashlib.sha256(f"{salt}:{nonce}".encode()).digest()
    return leading_zero_bits(digest) >= bits


def _key() -> str:
    from django.conf import settings
    return hashlib.sha256(("captcha:" + settings.SECRET_KEY).encode()).hexdigest()


def new_challenge() -> dict:
    from django.conf import settings
    return create_challenge(_key(), settings.CAPTCHA_BITS, settings.CAPTCHA_TTL_SECONDS)


def verify_once(sol) -> bool:
    """حل معتبر و استفاده‌نشده؟ استفاده ثبت می‌شود (cache.add اتمیک است)."""
    from django.conf import settings
    from django.core.cache import cache
    if not check_solution(_key(), sol, settings.CAPTCHA_BITS):
        return False
    return bool(cache.add(f"captcha:{sol['salt']}", 1, timeout=settings.CAPTCHA_TTL_SECONDS + 60))
