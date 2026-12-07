import json
import re
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import OTPChallenge, Role, RoleCode, Session, User, UserRole
from apps.audit.services import verify_chain

PHONE = "09121234567"
E164 = "+989121234567"
BASE = "/api/v1"


class CaptureSms:
    sent = []

    def send(self, phone, message):
        CaptureSms.sent.append((phone, message))


class FailingSms:
    def send(self, phone, message):
        raise RuntimeError("gateway down: " + message)


@override_settings(SMS_BACKEND="apps.accounts.tests.test_otp_flow.CaptureSms")
class OtpFlowTests(APITestCase):
    def setUp(self):
        cache.clear()
        CaptureSms.sent = []

    def _request_code(self, phone=PHONE):
        res = self.client.post(f"{BASE}/auth/otp/request", {"phone": phone}, format="json")
        self.assertEqual(res.status_code, 202)
        return res

    def _last_code(self):
        return re.search(r"\d{6}", CaptureSms.sent[-1][1]).group(0)

    def _login(self):
        self._request_code()
        res = self.client.post(f"{BASE}/auth/otp/verify", {"phone": PHONE, "code": self._last_code()}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        return res

    def test_invalid_phone_rejected(self):
        res = self.client.post(f"{BASE}/auth/otp/request", {"phone": "123"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "VALIDATION_ERROR")

    def test_request_sends_one_sms_and_cooldown_blocks_second(self):
        self._request_code()
        self._request_code()  # پاسخ یکسان، ولی پیامک دوم ارسال نمی‌شود
        self.assertEqual(len(CaptureSms.sent), 1)
        self.assertEqual(OTPChallenge.objects.count(), 1)
        self.assertEqual(len(OTPChallenge.objects.get().code_hash), 64)  # هش، نه خود کد

    def test_login_creates_user_with_role_and_http_only_cookie(self):
        res = self._login()
        user = User.objects.get(phone=E164)
        self.assertEqual(user.role_codes(), {RoleCode.PUBLIC_USER})
        self.assertFalse(user.has_usable_password())
        cookie = res.cookies[settings.REFRESH_COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        token = res.json()["access_token"]
        me = self.client.get(f"{BASE}/me", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["phone"], E164)

    def test_me_requires_auth(self):
        self.assertEqual(self.client.get(f"{BASE}/me").status_code, 401)
        res = self.client.get(f"{BASE}/me", HTTP_AUTHORIZATION="Bearer garbage")
        self.assertEqual(res.status_code, 401)

    def test_attempts_exhausted_blocks_even_correct_code(self):
        self._request_code()
        good = self._last_code()
        bad = "000000" if good != "000000" else "111111"
        for _ in range(settings.OTP_MAX_ATTEMPTS):
            res = self.client.post(f"{BASE}/auth/otp/verify", {"phone": PHONE, "code": bad}, format="json")
            self.assertEqual(res.status_code, 400)
        res = self.client.post(f"{BASE}/auth/otp/verify", {"phone": PHONE, "code": good}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(User.objects.filter(phone=E164).exists())

    def test_expired_code_rejected(self):
        self._request_code()
        OTPChallenge.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        res = self.client.post(f"{BASE}/auth/otp/verify", {"phone": PHONE, "code": self._last_code()}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_code_is_single_use(self):
        self._login()
        code = self._last_code()
        res = self.client.post(f"{BASE}/auth/otp/verify", {"phone": PHONE, "code": code}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_refresh_rotation_and_reuse_detection(self):
        self._login()
        old = self.client.cookies[settings.REFRESH_COOKIE_NAME].value
        res = self.client.post(f"{BASE}/auth/refresh")
        self.assertEqual(res.status_code, 200)
        new = res.cookies[settings.REFRESH_COOKIE_NAME].value
        self.assertNotEqual(old, new)
        # استفاده مجدد از توکن قدیمی => رد و ابطال کل نشست
        self.client.cookies[settings.REFRESH_COOKIE_NAME] = old
        self.assertEqual(self.client.post(f"{BASE}/auth/refresh").status_code, 401)
        self.client.cookies[settings.REFRESH_COOKIE_NAME] = new
        self.assertEqual(self.client.post(f"{BASE}/auth/refresh").status_code, 401)
        self.assertTrue(Session.objects.get().revoked_at)

    def test_refresh_rejects_foreign_origin(self):
        self._login()
        res = self.client.post(f"{BASE}/auth/refresh", HTTP_ORIGIN="https://evil.example")
        self.assertEqual(res.status_code, 403)

    def test_logout_revokes_access_token_immediately(self):
        token = self._login().json()["access_token"]
        auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        self.assertEqual(self.client.post(f"{BASE}/auth/logout", **auth).status_code, 204)
        self.assertEqual(self.client.get(f"{BASE}/me", **auth).status_code, 401)

    def test_staff_cannot_login_with_otp_only(self):
        user = User.objects.create_user(phone=E164)
        role, _ = Role.objects.get_or_create(code=RoleCode.ADMIN, defaults={"name": "مدیر"})
        UserRole.objects.create(user=user, role=role)
        self._request_code()
        res = self.client.post(f"{BASE}/auth/otp/verify", {"phone": PHONE, "code": self._last_code()}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "STRONG_AUTH_REQUIRED")
        self.assertFalse(Session.objects.exists())

    def test_audit_chain_is_valid_and_has_no_secrets(self):
        self._login()
        ok, bad_id = verify_chain()
        self.assertTrue(ok, bad_id)
        from apps.audit.models import AuditLog
        dump = str(list(AuditLog.objects.values()))
        self.assertNotIn(self._last_code(), dump)
        self.assertNotIn(PHONE, dump)

    def test_audit_log_is_append_only_in_orm(self):
        from apps.audit.models import AuditLog
        self._request_code()
        with self.assertRaises(RuntimeError):
            AuditLog.objects.all().delete()
        with self.assertRaises(RuntimeError):
            AuditLog.objects.all().update(action="x")

    @override_settings(SMS_BACKEND="apps.accounts.tests.test_otp_flow.FailingSms")
    def test_gateway_failure_is_silent_audited_and_does_not_block_retry(self):
        from apps.audit.models import AuditLog
        res = self._request_code()                       # پاسخ همچنان 202 یکسان
        self.assertEqual(OTPChallenge.objects.count(), 0)  # چالش بدون پیامک باقی نمی‌ماند
        row = AuditLog.objects.get(action="auth.otp.send_failed")
        self.assertNotIn("gateway down", json.dumps(row.metadata))   # متن پیام (حاوی کد) در ممیزی نیست
        with self.settings(SMS_BACKEND="apps.accounts.tests.test_otp_flow.CaptureSms"):
            self._request_code()                          # بدون انتظار زمان cooldown دوباره ارسال می‌شود
        self.assertEqual(len(CaptureSms.sent), 1)
