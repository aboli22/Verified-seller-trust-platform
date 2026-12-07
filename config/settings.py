"""تنظیمات DCITP. همه رازها از متغیر محیطی خوانده می‌شوند و هیچ پیش‌فرضی برای آن‌ها وجود ندارد."""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path):
    """بارگذاری ساده فایل .env برای توسعه (روی ویندوز هم کار می‌کند). متغیرهای از قبل تنظیم‌شده را تغییر نمی‌دهد.
    در تولید، متغیرها از env_file داکر می‌آیند و .env داخل تصویر نیست."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


_load_dotenv(BASE_DIR / ".env")


def env(name, default=None, required=False):
    value = os.environ.get(name, default)
    if required and not value:
        raise ImproperlyConfigured(f"متغیر محیطی الزامی تنظیم نشده است: {name}")
    return value


def env_list(name):
    return [item.strip() for item in env(name, "").split(",") if item.strip()]


DEBUG = env("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = env("DJANGO_SECRET_KEY", required=True)
JWT_SIGNING_KEY = env("JWT_SIGNING_KEY", required=True)
OTP_HMAC_KEY = env("OTP_HMAC_KEY", required=True)
NATIONAL_ID_HASH_KEY = env("NATIONAL_ID_HASH_KEY", required=True)
# رمزنگاری سطح فیلد/فایل: "kid:base64(32 بایت)" ؛ چند کلید با کاما، اولی فعال است (چرخش کلید)
FIELD_ENCRYPTION_KEYS = env("FIELD_ENCRYPTION_KEYS", required=True)
if len({SECRET_KEY, JWT_SIGNING_KEY, OTP_HMAC_KEY, NATIONAL_ID_HASH_KEY}) != 4:
    raise ImproperlyConfigured("کلیدهای SECRET_KEY، JWT_SIGNING_KEY، OTP_HMAC_KEY و NATIONAL_ID_HASH_KEY باید متفاوت باشند.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")
ALLOWED_ORIGINS = env_list("ALLOWED_ORIGINS")
TRUSTED_PROXY_COUNT = int(env("TRUSTED_PROXY_COUNT", "0"))

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "apps.core",
    "apps.audit",
    "apps.workflow",
    "apps.accounts",
    "apps.identity",
    "apps.business",
    "apps.channels",
    "apps.activity",
    "apps.notifications",
    "apps.complaints",
    "apps.reports",
    "apps.partners",
    "apps.adminops",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.CorrelationIdMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "accounts.User"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME", "dcitp"),
        "USER": env("DB_USER", "dcitp"),
        "PASSWORD": env("DB_PASSWORD", required=True),
        "HOST": env("DB_HOST", "127.0.0.1"),
        "PORT": env("DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        # ATOMIC_REQUESTS عمداً خاموش است: شمارنده تلاش‌های OTP باید حتی در پاسخ خطا ذخیره شود.
        "ATOMIC_REQUESTS": False,
        "OPTIONS": {"sslmode": env("DB_SSLMODE", "prefer")},
    }
}

CACHE_URL = env("CACHE_URL")
if CACHE_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": CACHE_URL}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fa"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.authentication.AccessTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "300/min",
        "otp_request": "5/min",
        "otp_verify": "10/min",
        "refresh": "30/min",
        "staff_login": "5/min",
        "staff_mfa": "10/min",
        "upload": "30/hour",
        "lookup": "120/min",
        "channel_verify": "20/hour",
        "complaint_submit": "10/hour",
        "complaint_track": "60/min",
        "captcha": "30/min",
    },
    "NUM_PROXIES": TRUSTED_PROXY_COUNT,  # 0 = فقط REMOTE_ADDR؛ هرگز None (هدر XFF قابل جعل می‌شود)
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
}

# --- احراز هویت و نشست ---
OTP_TTL_SECONDS = 120
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_MAX_PER_HOUR = 5
ACCESS_TOKEN_TTL_SECONDS = 15 * 60
REFRESH_TOKEN_TTL_SECONDS = 14 * 24 * 3600
REFRESH_COOKIE_NAME = "dcitp_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"
COOKIE_SECURE = not DEBUG

# --- ورود کارمندی ---
STAFF_SESSION_TTL_SECONDS = 8 * 3600       # انقضای مطلق نشست کارمند
STAFF_MAX_FAILURES = 5
STAFF_LOCK_SECONDS = 15 * 60
MFA_PENDING_TTL_SECONDS = 5 * 60

# --- اسناد ---
DOCUMENT_STORAGE_ROOT = env("DOCUMENT_STORAGE_ROOT", str(BASE_DIR / "private_storage"))  # خارج از هر مسیر عمومی
DOCUMENT_MAX_BYTES = 25 * 1024 * 1024
DOCUMENT_MAX_PER_USER = 30
DOCUMENT_SCANNER = env("DOCUMENT_SCANNER", "apps.identity.scanning.NoopScanner" if DEBUG else "")
LIVENESS_TTL_SECONDS = 30 * 60
# نگهداری مدارک هویتی پس از تصمیم نهایی احراز (روز). ۰ = بدون حذف خودکار تا سیاست نگهداری نهایی شود (بند ۱۸ سند).
DOCUMENT_RETENTION_DAYS = int(env("DOCUMENT_RETENTION_DAYS", "0")) or None
CLAMD_HOST = env("CLAMD_HOST", "clamav")
CLAMD_PORT = int(env("CLAMD_PORT", "3310"))
CLAMD_SOCKET = env("CLAMD_SOCKET", "")
CLAMD_TIMEOUT = 20

# کپچای اثبات کار برای شکایت ناشناس (۱۷ بیت ≈ ۱۳۱ هزار هش؛ چند ثانیه در مرورگر)
CAPTCHA_ENABLED = True
CAPTCHA_BITS = 17
CAPTCHA_TTL_SECONDS = 300

# --- کسب‌وکار، حساب‌های دیجیتال، شناسه فعالیت ---
MAX_BUSINESSES_PER_PERSON = 10
MAX_ACCOUNTS_PER_BUSINESS = 20
CHALLENGE_TTL_HOURS = 72
CHALLENGE_MAX_PER_DAY = 5
CHALLENGE_MAX_CHECKS = 30
ACCOUNT_VERIFICATION_TTL_DAYS = 180
APPEAL_WINDOW_DAYS = 14
MAX_OPEN_COMPLAINTS_PER_TARGET = 3
ACTIVITY_ID_TTL_DAYS = 365
# شرط صدور شناسه: داشتن حداقل یک حساب دیجیتال تأییدشده (قابل تنظیم تا سیاست نهایی روشن شود)
ACTIVITY_ID_REQUIRES_VERIFIED_ACCOUNT = True
PUBLIC_BASE_URL = env("PUBLIC_BASE_URL", "http://localhost:5173" if DEBUG else None, required=not DEBUG).rstrip("/")

import json as _json

# درگاه پیامک HTTP عمومی (SMS_BACKEND=apps.core.sms.HttpSmsBackend). هدرها و بدنه JSON هستند؛ مثال در deploy/README.md
SMS_HTTP_URL = env("SMS_HTTP_URL", "")
SMS_HTTP_METHOD = env("SMS_HTTP_METHOD", "POST")
SMS_HTTP_ENCODING = env("SMS_HTTP_ENCODING", "json")  # json | form
SMS_HTTP_HEADERS = _json.loads(env("SMS_HTTP_HEADERS", "{}"))
SMS_HTTP_BODY = _json.loads(env("SMS_HTTP_BODY", "{}"))
SMS_HTTP_SUCCESS_CONTAINS = env("SMS_HTTP_SUCCESS_CONTAINS", "")
SMS_HTTP_TIMEOUT = int(env("SMS_HTTP_TIMEOUT", "10"))
SMS_BACKEND = env("SMS_BACKEND", "apps.core.sms.ConsoleSmsBackend" if DEBUG else "apps.core.sms.NotConfiguredSmsBackend")

# --- امنیت انتقال ---
if not DEBUG:
    if not ALLOWED_HOSTS:
        raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS در تولید الزامی است.")
    if not CACHE_URL:
        raise ImproperlyConfigured("CACHE_URL در تولید الزامی است (rate limit مشترک).")
    if not DOCUMENT_SCANNER:
        raise ImproperlyConfigured("DOCUMENT_SCANNER در تولید الزامی است (اسکن بدافزار پیش از پذیرش مدارک).")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False
    if env("BEHIND_TLS_PROXY", "0") == "1":
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
else:
    ALLOWED_HOSTS = ALLOWED_HOSTS or ["localhost", "127.0.0.1"]

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 1_000_000

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
