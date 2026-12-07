from django.http import JsonResponse
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class DomainError(APIException):
    """خطای قاعده کسب‌وکار با کد پایدار برای فرانت‌اند."""

    def __init__(self, code, message, status_code=400):
        super().__init__(detail=message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _cid(request):
    inner = getattr(request, "_request", request)
    return getattr(inner, "correlation_id", "")


def error_response(request, code, message, http_status, fields=None):
    body = {"error": {"code": code, "message": message, "correlation_id": _cid(request)}}
    if fields:
        body["error"]["fields"] = fields
    return Response(body, status=http_status)


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # خطای پیش‌بینی‌نشده؛ Django هندلر 500 عمومی را اجرا می‌کند و جزئیات فاش نمی‌شود.
    request = context.get("request")
    if isinstance(exc, DomainError):
        return error_response(request, exc.code, exc.message, exc.status_code)
    if isinstance(exc, ValidationError):
        detail = exc.detail
        fields = detail if isinstance(detail, dict) else None
        return error_response(request, "VALIDATION_ERROR", "داده‌های ورودی معتبر نیست.", 400, fields)
    mapping = {
        status.HTTP_401_UNAUTHORIZED: ("UNAUTHENTICATED", "احراز هویت لازم است."),
        status.HTTP_403_FORBIDDEN: ("FORBIDDEN", "دسترسی مجاز نیست."),
        status.HTTP_404_NOT_FOUND: ("NOT_FOUND", "یافت نشد."),
        status.HTTP_405_METHOD_NOT_ALLOWED: ("METHOD_NOT_ALLOWED", "روش درخواست مجاز نیست."),
        status.HTTP_429_TOO_MANY_REQUESTS: ("RATE_LIMITED", "تعداد درخواست‌ها زیاد است. کمی بعد تلاش کنید."),
    }
    code, message = mapping.get(response.status_code, ("ERROR", "خطا در پردازش درخواست."))
    new = error_response(request, code, message, response.status_code)
    for header in ("Retry-After", "WWW-Authenticate"):
        if header in response:
            new[header] = response[header]
    return new


def server_error(request, *args, **kwargs):
    return JsonResponse(
        {"error": {"code": "INTERNAL_ERROR", "message": "خطای داخلی سرور.", "correlation_id": getattr(request, "correlation_id", "")}},
        status=500,
    )


def not_found(request, *args, **kwargs):
    return JsonResponse(
        {"error": {"code": "NOT_FOUND", "message": "یافت نشد.", "correlation_id": getattr(request, "correlation_id", "")}},
        status=404,
    )
