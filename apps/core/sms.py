"""رابط ارسال پیامک. درگاه واقعی باید در این رابط پیاده‌سازی و با SMS_BACKEND انتخاب شود."""
import logging

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


class SmsBackend:
    def send(self, phone: str, message: str) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleSmsBackend(SmsBackend):
    """فقط برای توسعه: پیام را در لاگ چاپ می‌کند. در حالت DEBUG=0 غیرفعال است."""

    def send(self, phone, message):
        if settings.COOKIE_SECURE:  # یعنی DEBUG=0
            raise ImproperlyConfigured("ConsoleSmsBackend فقط در حالت توسعه مجاز است.")
        logger.warning("[DEV SMS] to=%s message=%s", phone, message)


class NotConfiguredSmsBackend(SmsBackend):
    def send(self, phone, message):
        raise ImproperlyConfigured("درگاه پیامک تنظیم نشده است (SMS_BACKEND). ارسال کد ممکن نیست.")


class HttpSmsBackend(SmsBackend):
    """درگاه پیامک HTTP قابل‌پیکربندی با تنظیمات SMS_HTTP_* (آدرس، هدرها، قالب بدنه). در تولید فقط https."""

    def send(self, phone, message):
        from .sms_http import send_http

        if not settings.SMS_HTTP_URL:
            raise ImproperlyConfigured("SMS_HTTP_URL تنظیم نشده است.")
        send_http(url=settings.SMS_HTTP_URL, method=settings.SMS_HTTP_METHOD, headers=settings.SMS_HTTP_HEADERS,
                  body_template=settings.SMS_HTTP_BODY, encoding=settings.SMS_HTTP_ENCODING, timeout=settings.SMS_HTTP_TIMEOUT,
                  success_contains=settings.SMS_HTTP_SUCCESS_CONTAINS, allow_insecure=not settings.COOKIE_SECURE,
                  phone=phone, message=message)


def get_sms_backend() -> SmsBackend:
    return import_string(settings.SMS_BACKEND)()
