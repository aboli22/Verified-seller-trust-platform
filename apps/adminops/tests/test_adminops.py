import json
import re

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from datetime import timedelta
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import OTPChallenge, RoleCode, User
from apps.accounts.tests.test_otp_flow import CaptureSms
from apps.identity.tests.helpers import BASE, public_client, staff_client
from apps.workflow.models import StatusHistory

SMS = "apps.accounts.tests.test_otp_flow.CaptureSms"
PHONE = "09127777777"
REASON = "بررسی مدیریتی انجام شد و تصمیم ثبت می‌شود."


def otp_login(phone):
    """ورود تازه با OTP (زمان انتظار ارسال مجدد را برای آزمون صفر می‌کند)."""
    cache.clear()
    OTPChallenge.objects.update(created_at=timezone.now() - timedelta(minutes=5))
    c = APIClient()
    c.post(f"{BASE}/auth/otp/request", {"phone": phone}, format="json")
    code = re.search(r"\d{6}", CaptureSms.sent[-1][1]).group(0)
    return c.post(f"{BASE}/auth/otp/verify", {"phone": phone, "code": code}, format="json")


@override_settings(SMS_BACKEND=SMS)
class AdminOpsTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin, self.admin_user, _ = staff_client("admin@example.com", "09120000041", RoleCode.ADMIN)

    def target(self):
        client = public_client(PHONE)
        return client, User.objects.get(phone="+98" + PHONE[1:])

    def test_access_control(self):
        self.assertEqual(public_client("09122222222").get(f"{BASE}/admin/users").status_code, 403)
        case, _, _ = staff_client("case@example.com", "09120000042", RoleCode.CASE_REVIEWER)
        self.assertEqual(case.get(f"{BASE}/admin/users").status_code, 403)
        self.assertEqual(APIClient().get(f"{BASE}/admin/users").status_code, 401)

    def test_search_is_exact_and_masks_phone(self):
        _, user = self.target()
        res = self.admin.get(f"{BASE}/admin/users?query={PHONE}")
        self.assertEqual(res.status_code, 200)
        rows = res.json()["results"]
        self.assertEqual([r["id"] for r in rows], [str(user.id)])
        self.assertNotIn(user.phone, json.dumps(rows))
        self.assertTrue(rows[0]["phone"].startswith("+98912***"))
        by_mail = self.admin.get(f"{BASE}/admin/users?query=admin@example.com").json()["results"]
        self.assertEqual(by_mail[0]["roles"], ["ADMIN"])
        self.assertTrue(by_mail[0]["has_mfa"])
        self.assertEqual(self.admin.get(f"{BASE}/admin/users?query=abc").status_code, 400)

    def test_lock_revokes_sessions_blocks_login_and_unlock_restores(self):
        client, user = self.target()
        self.assertEqual(client.get(f"{BASE}/me").status_code, 200)
        url = f"{BASE}/admin/users/{user.id}/status"
        self.assertEqual(self.admin.post(url, {"status": "LOCKED", "reason": "کوتاه"}, format="json").json()["error"]["code"], "REASON_REQUIRED")
        res = self.admin.post(url, {"status": "LOCKED", "reason": REASON}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(client.get(f"{BASE}/me").status_code, 401)             # دسترسی فعلی فوراً قطع شد
        self.assertEqual(otp_login(PHONE).status_code, 400)                      # ورود تازه هم رد می‌شود
        self.assertTrue(StatusHistory.objects.filter(entity_type="user", entity_id=str(user.id), to_status="LOCKED").exists())
        self.assertEqual(self.admin.post(url, {"status": "LOCKED", "reason": REASON}, format="json").json()["error"]["code"], "INVALID_TRANSITION")
        self.assertEqual(self.admin.post(url, {"status": "ACTIVE", "reason": REASON}, format="json").status_code, 200)
        self.assertEqual(otp_login(PHONE).status_code, 200)

    def test_cannot_change_own_account(self):
        me = self.admin_user.id
        self.assertEqual(self.admin.post(f"{BASE}/admin/users/{me}/status", {"status": "DISABLED", "reason": REASON}, format="json").status_code, 403)
        self.assertEqual(self.admin.post(f"{BASE}/admin/users/{me}/roles", {"role": "AUDITOR", "action": "GRANT", "reason": REASON}, format="json").status_code, 403)

    def test_role_grant_revoke_and_preconditions(self):
        target_client, target_user, _ = staff_client("case@example.com", "09120000042", RoleCode.CASE_REVIEWER)
        self.assertEqual(target_client.get(f"{BASE}/admin/reports/summary").status_code, 403)
        url = f"{BASE}/admin/users/{target_user.id}/roles"
        res = self.admin.post(url, {"role": "AUDITOR", "action": "GRANT", "reason": REASON}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["roles"], ["AUDITOR", "CASE_REVIEWER"])
        self.assertEqual(target_client.get(f"{BASE}/admin/reports/summary").status_code, 200)  # نقش جدید فوراً مؤثر است
        dup = self.admin.post(url, {"role": "AUDITOR", "action": "GRANT", "reason": REASON}, format="json")
        self.assertEqual(dup.json()["error"]["code"], "ALREADY_ASSIGNED")
        self.assertEqual(self.admin.post(url, {"role": "OWNER", "action": "GRANT", "reason": REASON}, format="json").status_code, 400)
        revoke = self.admin.post(url, {"role": "AUDITOR", "action": "REVOKE", "reason": REASON}, format="json")
        self.assertEqual(revoke.status_code, 200)
        self.assertEqual(target_client.get(f"{BASE}/admin/reports/summary").status_code, 401)  # نشست قدیمی باطل شد
        again = self.admin.post(url, {"role": "AUDITOR", "action": "REVOKE", "reason": REASON}, format="json")
        self.assertEqual(again.json()["error"]["code"], "NOT_ASSIGNED")

    def test_cannot_grant_staff_role_to_user_without_staff_credentials(self):
        _, user = self.target()
        res = self.admin.post(f"{BASE}/admin/users/{user.id}/roles", {"role": "ID_REVIEWER", "action": "GRANT", "reason": REASON}, format="json")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()["error"]["code"], "STAFF_CREDENTIALS_REQUIRED")
        self.assertNotIn("ID_REVIEWER", User.objects.get(pk=user.pk).role_codes())

    def test_force_logout(self):
        client, user = self.target()
        url = f"{BASE}/admin/users/{user.id}/sessions/revoke"
        self.assertEqual(self.admin.post(url, {"reason": "کوتاه"}, format="json").status_code, 400)
        self.assertEqual(self.admin.post(url, {"reason": REASON}, format="json").json(), {"revoked": 1})
        self.assertEqual(client.get(f"{BASE}/me").status_code, 401)
