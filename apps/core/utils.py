from django.conf import settings


def client_ip(request):
    """IP کاربر. فقط وقتی X-Forwarded-For را باور می‌کنیم که تعداد پراکسی معتمد تنظیم شده باشد."""
    remote = request.META.get("REMOTE_ADDR")
    count = settings.TRUSTED_PROXY_COUNT
    if count <= 0:
        return remote
    xff = [p.strip() for p in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
    if len(xff) >= count:
        return xff[-count]
    return remote


def mask_phone(phone):
    return f"{phone[:6]}***{phone[-4:]}" if phone and len(phone) > 10 else "***"
