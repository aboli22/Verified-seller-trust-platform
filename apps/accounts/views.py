from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.exceptions import error_response
from apps.core.utils import client_ip

from . import services_otp as otp
from . import services_staff as staff
from . import tokens
from .serializers import MeSerializer, OtpVerifySerializer, PhoneSerializer, StaffLoginSerializer, StaffMfaSerializer

GENERIC_ACCEPTED = "اگر شماره معتبر باشد، کد تأیید ارسال می‌شود."


def _set_refresh_cookie(response, raw):
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME, raw, max_age=settings.REFRESH_TOKEN_TTL_SECONDS,
        httponly=True, secure=settings.COOKIE_SECURE, samesite="Strict", path=settings.REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response):
    response.delete_cookie(settings.REFRESH_COOKIE_NAME, path=settings.REFRESH_COOKIE_PATH, samesite="Strict")


def _token_body(access):
    return {"access_token": access, "token_type": "Bearer", "expires_in": settings.ACCESS_TOKEN_TTL_SECONDS}


class OtpRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp_request"

    def post(self, request):
        s = PhoneSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        otp.request_otp(s.validated_data["phone"], ip=client_ip(request), correlation_id=request.correlation_id)
        return Response({"detail": GENERIC_ACCEPTED}, status=202)


class OtpVerifyView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp_verify"

    def post(self, request):
        s = OtpVerifySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        ip = client_ip(request)
        result = otp.verify_otp(s.validated_data["phone"], s.validated_data["code"], ip=ip, correlation_id=request.correlation_id)
        if result.status == otp.STAFF_STRONG_AUTH:
            return error_response(request, "STRONG_AUTH_REQUIRED", "برای این حساب ورود کارمندی با رمز و تأیید دومرحله‌ای لازم است.", 403)
        if result.status != otp.OK:
            return error_response(request, "INVALID_OTP", "کد نادرست یا منقضی شده است.", 400)
        access, raw = tokens.issue_session(
            result.user, ip=ip, user_agent=request.META.get("HTTP_USER_AGENT", ""), correlation_id=request.correlation_id
        )
        response = Response({**_token_body(access), "user": MeSerializer(result.user).data})
        _set_refresh_cookie(response, raw)
        return response


class RefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "refresh"

    def post(self, request):
        origin = request.headers.get("Origin")
        if origin and origin not in settings.ALLOWED_ORIGINS:
            return error_response(request, "FORBIDDEN", "دسترسی مجاز نیست.", 403)
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        result = tokens.rotate_refresh(
            raw, ip=client_ip(request), user_agent=request.META.get("HTTP_USER_AGENT", ""),
            correlation_id=request.correlation_id,
        ) if raw else None
        if result is None:
            response = error_response(request, "UNAUTHENTICATED", "نشست معتبر نیست؛ دوباره وارد شوید.", 401)
            _clear_refresh_cookie(response)
            return response
        access, new_raw = result
        response = Response(_token_body(access))
        _set_refresh_cookie(response, new_raw)
        return response


class LogoutView(APIView):
    def post(self, request):
        tokens.revoke_session(request.auth, actor_id=request.user.id, ip=client_ip(request), correlation_id=request.correlation_id)
        response = Response(status=204)
        _clear_refresh_cookie(response)
        return response


class MeView(APIView):
    def get(self, request):
        return Response(MeSerializer(request.user).data)


class StaffLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "staff_login"

    def post(self, request):
        s = StaffLoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        result, token = staff.password_step(
            s.validated_data["email"], s.validated_data["password"], ip=client_ip(request), correlation_id=request.correlation_id
        )
        if result.status != staff.MFA_REQUIRED:
            return error_response(request, "INVALID_CREDENTIALS", "ایمیل یا رمز عبور نادرست است.", 401)
        return Response({"mfa_required": True, "mfa_token": token, "expires_in": settings.MFA_PENDING_TTL_SECONDS})


class StaffMfaView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "staff_mfa"

    def post(self, request):
        s = StaffMfaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        ip = client_ip(request)
        result = staff.mfa_step(s.validated_data["mfa_token"], s.validated_data["code"], ip=ip, correlation_id=request.correlation_id)
        if result.status != staff.OK:
            return error_response(request, "INVALID_CREDENTIALS", "کد نادرست یا منقضی شده است.", 401)
        access, raw = tokens.issue_session(
            result.user, ip=ip, user_agent=request.META.get("HTTP_USER_AGENT", ""),
            correlation_id=request.correlation_id, mfa=True,
        )
        response = Response({**_token_body(access), "user": MeSerializer(result.user).data})
        _set_refresh_cookie(response, raw)
        return response
