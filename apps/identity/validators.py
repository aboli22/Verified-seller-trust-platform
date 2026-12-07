import re

from apps.accounts.services_otp import normalize_digits


def normalize_national_id(raw: str) -> str:
    """کد ملی ایران: ۱۰ رقم، رقم کنترل معتبر، بدون ارقام تکراری. در غیر این صورت ValueError."""
    nid = normalize_digits(raw or "").strip()
    if not re.fullmatch(r"\d{10}", nid) or len(set(nid)) == 1:
        raise ValueError("invalid national id")
    digits = [int(c) for c in nid]
    remainder = sum(d * (10 - i) for i, d in enumerate(digits[:9])) % 11
    check = remainder if remainder < 2 else 11 - remainder
    if digits[9] != check:
        raise ValueError("invalid national id")
    return nid


def sniff_mime(head: bytes):
    """نوع واقعی فایل از روی بایت‌های ابتدایی (به Content-Type ارسالی کاربر اعتماد نمی‌شود)."""
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[4:8] == b"ftyp":
        return "video/mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    return None
