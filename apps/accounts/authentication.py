import jwt
from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import Session
from .tokens import ISSUER


class AccessTokenAuthentication(BaseAuthentication):
    """Bearer JWT کوتاه‌مدت + بررسی وجود و عدم ابطال نشست در پایگاه داده (ابطال فوری ممکن است)."""

    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        header = request.META.get("HTTP_AUTHORIZATION", "")
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return None
        try:
            claims = jwt.decode(
                parts[1], settings.JWT_SIGNING_KEY, algorithms=["HS256"], issuer=ISSUER,
                options={"require": ["exp", "iat", "sub", "sid", "iss"]},
            )
            if claims.get("typ") != "access":
                raise jwt.InvalidTokenError("typ")
        except jwt.PyJWTError:
            raise AuthenticationFailed("invalid token")
        session = (
            Session.objects.select_related("user")
            .filter(id=claims["sid"], user_id=claims["sub"], revoked_at__isnull=True, expires_at__gt=timezone.now())
            .first()
        )
        if session is None or not session.user.is_active:
            raise AuthenticationFailed("invalid token")
        return session.user, session
