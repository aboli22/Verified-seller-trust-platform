import re
import uuid

_CID_RE = re.compile(r"^[A-Za-z0-9\-]{8,64}$")


class CorrelationIdMiddleware:
    """هر درخواست یک correlation id دارد؛ مقدار ورودی فقط در صورت معتبر بودن پذیرفته می‌شود."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        cid = request.headers.get("X-Correlation-ID", "")
        if not _CID_RE.match(cid):
            cid = uuid.uuid4().hex
        request.correlation_id = cid
        response = self.get_response(request)
        response["X-Correlation-ID"] = cid
        return response


class SecurityHeadersMiddleware:
    """هدرهای امنیتی برای پاسخ‌های API (برای صفحات HTML عمومی بعداً CSP جداگانه تعریف می‌شود)."""

    HEADERS = {
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cache-Control": "no-store",
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        for key, value in self.HEADERS.items():
            response.headers.setdefault(key, value)
        return response
