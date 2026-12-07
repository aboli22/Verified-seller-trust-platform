"""یک فایل .env توسعه با کلیدهای تصادفی تازه می‌سازد. هرگز خروجی را commit یا در تولید استفاده نکنید."""
import base64
import os
import secrets
import sys

if os.path.exists(".env") and "--force" not in sys.argv:
    sys.exit(".env از قبل وجود دارد (برای بازنویسی --force بدهید).")

b64 = lambda: base64.b64encode(os.urandom(32)).decode()
lines = [
    "DJANGO_DEBUG=1",
    f"DJANGO_SECRET_KEY={secrets.token_urlsafe(64)}",
    f"JWT_SIGNING_KEY={secrets.token_urlsafe(64)}",
    f"OTP_HMAC_KEY={secrets.token_urlsafe(64)}",
    f"NATIONAL_ID_HASH_KEY={secrets.token_urlsafe(64)}",
    f"FIELD_ENCRYPTION_KEYS=v1:{b64()}",
    "DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1",
    "ALLOWED_ORIGINS=http://localhost:5173",
    "DB_NAME=dcitp", "DB_USER=dcitp", "DB_PASSWORD=dev-only-password",
    "DB_HOST=127.0.0.1", "DB_PORT=5432", "TRUSTED_PROXY_COUNT=0",
]
with open(".env", "w") as f:
    f.write("\n".join(lines) + "\n")
os.chmod(".env", 0o600)
print(".env ساخته شد.")
