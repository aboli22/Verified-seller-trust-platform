from django.core.cache import cache
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import captcha


class CaptchaChallengeView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "captcha"

    def get(self, request):
        return Response(captcha.new_challenge())


class HealthView(APIView):
    """سلامت برای پایش (پایگاه داده و کش). جزئیاتی افشا نمی‌کند؛ دسترسی خارجی را در پراکسی ببندید."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            cache.set("health-probe", 1, 10)
            healthy = cache.get("health-probe") == 1
        except Exception:
            healthy = False
        return Response({"status": "ok" if healthy else "degraded"}, status=200 if healthy else 503)
