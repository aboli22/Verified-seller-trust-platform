"""نرمال‌سازی شناسه صفحات. فقط ASCII پذیرفته می‌شود تا حمله هم‌شکل (homoglyph) ممکن نباشد.
نشانی (URL) هرگز از کاربر ذخیره نمی‌شود؛ از روی شناسه نرمال‌شده ساخته می‌شود."""
import re

PLATFORMS = ["INSTAGRAM", "TELEGRAM", "EITAA", "BALE", "RUBIKA", "DIVAR", "WEBSITE", "OTHER"]

_PATTERNS = {
    "INSTAGRAM": r"[a-z0-9._]{1,30}",
    "TELEGRAM": r"[a-z][a-z0-9_]{4,31}",
    "EITAA": r"[a-z0-9_]{3,64}",
    "BALE": r"[a-z0-9_]{3,64}",
    "RUBIKA": r"[a-z0-9_]{3,64}",
    "DIVAR": r"[a-z0-9_-]{3,64}",
    "OTHER": r"[a-z0-9._-]{3,64}",
}
_HOSTS = {
    "INSTAGRAM": {"instagram.com", "www.instagram.com"},
    "TELEGRAM": {"t.me", "telegram.me"},
    "EITAA": {"eitaa.com"},
    "BALE": {"ble.ir", "bale.ai"},
    "RUBIKA": {"rubika.ir"},
}
_CANONICAL = {
    "INSTAGRAM": "https://instagram.com/{h}",
    "TELEGRAM": "https://t.me/{h}",
    "EITAA": "https://eitaa.com/{h}",
    "BALE": "https://ble.ir/{h}",
    "RUBIKA": "https://rubika.ir/{h}",
}
_URL_RE = re.compile(r"^(?:https?://)?([^/\s]+)/@?([^/?#\s]+)/?(?:[?#].*)?$", re.I)
_DOMAIN_RE = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$")


def normalize_domain(raw: str) -> str:
    value = re.sub(r"^https?://", "", (raw or "").strip(), flags=re.I)
    value = re.split(r"[/?#]", value, maxsplit=1)[0].lower()
    if value.startswith("www."):
        value = value[4:]
    if not _DOMAIN_RE.match(value):
        raise ValueError("invalid domain")
    return value


def normalize_handle(platform: str, raw: str) -> str:
    if platform not in PLATFORMS:
        raise ValueError("invalid platform")
    if platform == "WEBSITE":
        return normalize_domain(raw)
    value = (raw or "").strip()
    match = _URL_RE.match(value)
    if match and platform in _HOSTS:
        if match.group(1).lower() not in _HOSTS[platform]:
            raise ValueError("host mismatch")
        value = match.group(2)
    value = value.lstrip("@").lower()
    if not re.fullmatch(_PATTERNS[platform], value):
        raise ValueError("invalid handle")
    return value


def canonical_url(platform: str, handle: str) -> str:
    if platform == "WEBSITE":
        return f"https://{handle}"
    template = _CANONICAL.get(platform)
    return template.format(h=handle) if template else ""
