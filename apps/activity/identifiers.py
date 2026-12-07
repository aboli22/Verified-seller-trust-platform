"""شناسه عمومی: ACT-<10 نویسه تصادفی>-<نویسه کنترلی>. ۵۰ بیت آنتروپی از CSPRNG؛ بدون هیچ اطلاعات هویتی."""
import re
import secrets

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # بدون I، L، O، U
_RE = re.compile(r"^ACT-([0-9A-HJKMNP-TV-Z]{10})-([0-9A-HJKMNP-TV-Z])$")


def _check_char(body: str) -> str:
    return ALPHABET[sum((i + 1) * ALPHABET.index(c) for i, c in enumerate(body)) % 32]


def generate_identifier() -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(10))
    return f"ACT-{body}-{_check_char(body)}"


def parse_identifier(raw):
    """شناسه را نرمال می‌کند؛ اگر قالب یا نویسه کنترلی درست نباشد None (بدون مراجعه به پایگاه داده)."""
    value = re.sub(r"\s", "", (raw or "")).upper()
    match = _RE.match(value)
    if not match or _check_char(match.group(1)) != match.group(2):
        return None
    return value
