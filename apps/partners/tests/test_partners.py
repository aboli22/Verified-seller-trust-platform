import json
import re
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import RoleCode
from apps.activity.tests.helpers import verified_owner, verify_website
from apps.audit.models import AuditLog
from apps.identity.tests.helpers import BASE, public_client, staff_client
from apps.partners.models import ApiClient

SMS = "apps.accounts.tests.test_otp_flow.CaptureSms"
KEY_RE = re.compile(r"^dcitp_[0-9a-f]{8}\.[A-Za-z0-9_-]{43}$")


def pget(key, path, **extra):
    return APIClient().get(f"{BASE}{path}", HTTP_AUTHORIZATION=f"ApiKey {key}", **extra)


@override_settings(SMS_BACKEND=SMS)
class PartnerBase(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin, self.admin_user, _ = staff_client("admin@example.com", "09120000031", RoleCode.ADMIN)

    def create(self, **over):
        body = {"client_name": "Partner One", "scopes": ["activity:read", "account:read"], "rate_limit_per_min": 60}
        body.update(over)
        return self.admin.post(f"{BASE}/admin/api-clients", body, format="json")

    def key(self, **over):
        res = self.create(**over)
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()["id"], res.json()["api_key"]

    def target(self):
        c, _, biz = verified_owner("09121111111")
        acc, _ = verify_website(c, biz, "shop-a.ir")
        ident = c.post(f"{BASE}/businesses/{biz}/activity-id").json()["identifier"]
        return c, biz, acc, ident


class AdminClientTests(PartnerBase):
    def test_admin_only_and_key_shown_once_and_hashed(self):
        self.assertEqual(public_client("09122222222").post(f"{BASE}/admin/api-clients", {}, format="json").status_code, 403)
        case, _, _ = staff_client("case@example.com", "09120000032", RoleCode.CASE_REVIEWER)
        self.assertEqual(case.get(f"{BASE}/admin/api-clients").status_code, 403)
        res = self.create()
        key = res.json()["api_key"]
        self.assertRegex(key, KEY_RE)
        row = ApiClient.objects.get()
        self.assertNotEqual(row.key_hash, key)
        secret_part = key.split(".")[1]
        self.assertNotIn(secret_part, row.key_hash)
        listing = self.admin.get(f"{BASE}/admin/api-clients").json()
        self.assertNotIn("api_key", listing[0])
        self.assertNotIn("key_hash", listing[0])
        self.assertEqual(listing[0]["key_prefix"], key[6:14])
        self.assertNotIn(secret_part, json.dumps(list(AuditLog.objects.values("metadata", "action")), default=str))

    def test_validation(self):
        self.assertEqual(self.create(scopes=["admin:all"]).status_code, 400)
        self.assertEqual(self.create(scopes=[]).status_code, 400)
        self.assertEqual(self.create(rate_limit_per_min=0).status_code, 400)
        self.assertEqual(self.create(rate_limit_per_min=601).status_code, 400)
        self.assertEqual(self.create(allowed_ips=["not-an-ip"]).json()["error"]["code"], "INVALID_IP")
        self.assertEqual(self.create().status_code, 201)
        self.assertEqual(self.create().json()["error"]["code"], "NAME_EXISTS")

    def test_lifecycle_suspend_revoke_rotate(self):
        cid, key = self.key()
        _, _, _, ident = self.target()
        path = f"/partner/activity-ids/{ident}"
        self.assertEqual(pget(key, path).status_code, 200)
        short = self.admin.post(f"{BASE}/admin/api-clients/{cid}/status", {"status": "SUSPENDED", "reason": "کوتاه"}, format="json")
        self.assertEqual(short.json()["error"]["code"], "REASON_REQUIRED")
        self.admin.post(f"{BASE}/admin/api-clients/{cid}/status", {"status": "SUSPENDED", "reason": "بررسی الگوی مصرف مشکوک"}, format="json")
        self.assertEqual(pget(key, path).status_code, 401)  # تعلیق فوری اثر می‌کند
        self.admin.post(f"{BASE}/admin/api-clients/{cid}/status", {"status": "ACTIVE", "reason": "بررسی تمام شد و مشکلی نبود"}, format="json")
        self.assertEqual(pget(key, path).status_code, 200)
        rotated = self.admin.post(f"{BASE}/admin/api-clients/{cid}/rotate").json()
        self.assertRegex(rotated["api_key"], KEY_RE)
        self.assertEqual(pget(key, path).status_code, 401)             # کلید قدیمی بی‌اعتبار
        self.assertEqual(pget(rotated["api_key"], path).status_code, 200)
        self.admin.post(f"{BASE}/admin/api-clients/{cid}/status", {"status": "REVOKED", "reason": "قرارداد همکاری خاتمه یافت"}, format="json")
        self.assertEqual(pget(rotated["api_key"], path).status_code, 401)
        again = self.admin.post(f"{BASE}/admin/api-clients/{cid}/status", {"status": "ACTIVE", "reason": "بازگرداندن نباید ممکن باشد"}, format="json")
        self.assertEqual(again.json()["error"]["code"], "INVALID_TRANSITION")
        self.assertEqual(self.admin.post(f"{BASE}/admin/api-clients/{cid}/rotate").status_code, 409)


class PartnerApiTests(PartnerBase):
    def test_activity_lookup_payload_and_auth_failures(self):
        _, key = self.key()
        _, _, _, ident = self.target()
        res = pget(key, f"/partner/activity-ids/{ident}")
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertEqual(body["status"], "ACTIVE")
        self.assertFalse(body["transaction_guarantee"])
        self.assertEqual(body["verified_accounts"][0]["handle"], "shop-a.ir")
        self.assertNotIn("contact", body)
        self.assertNotIn("owner_display_name", body)
        self.assertEqual(res["X-RateLimit-Limit"], "60")
        self.assertEqual(pget(key, "/partner/activity-ids/ACT-0000000000-1").status_code, 404)
        self.assertEqual(APIClient().get(f"{BASE}/partner/activity-ids/{ident}").status_code, 401)
        fake = "dcitp_" + "ab" * 4 + "." + "A" * 43
        for bad in [fake, "garbage", key[:-1] + ("A" if key[-1] != "A" else "B")]:
            self.assertEqual(pget(bad, f"/partner/activity-ids/{ident}").status_code, 401, bad)
        # توکن کاربر عادی با API همکار پذیرفته نمی‌شود و برعکس
        user = public_client("09123333333")
        self.assertEqual(user.get(f"{BASE}/partner/activity-ids/{ident}").status_code, 401)
        self.assertEqual(pget(key, "/me").status_code, 401)

    def test_scopes_enforced(self):
        _, only_account = self.key(client_name="Partner A", scopes=["account:read"])
        _, only_activity = self.key(client_name="Partner B", scopes=["activity:read"])
        _, _, _, ident = self.target()
        self.assertEqual(pget(only_account, f"/partner/activity-ids/{ident}").status_code, 403)
        self.assertEqual(pget(only_activity, "/partner/accounts/lookup?platform=WEBSITE&handle=shop-a.ir").status_code, 403)
        self.assertEqual(pget(only_account, "/partner/accounts/lookup?platform=WEBSITE&handle=shop-a.ir").status_code, 200)

    def test_account_lookup(self):
        _, key = self.key()
        c, biz, acc, ident = self.target()
        ok = pget(key, "/partner/accounts/lookup?platform=WEBSITE&handle=https://www.Shop-A.ir/").json()
        self.assertTrue(ok["verified"])
        self.assertEqual(ok["identifier"], ident)
        self.assertFalse(ok["transaction_guarantee"])
        self.assertEqual(pget(key, "/partner/accounts/lookup?platform=WEBSITE&handle=other.ir").json(), {"platform": "WEBSITE", "handle": "other.ir", "verified": False})
        self.assertEqual(pget(key, "/partner/accounts/lookup?platform=FACEBOOK&handle=x").status_code, 400)
        c.post(f"{BASE}/digital-accounts/{acc}/remove", {"reason": "حذف آزمایشی"}, format="json")
        self.assertFalse(pget(key, "/partner/accounts/lookup?platform=WEBSITE&handle=shop-a.ir").json()["verified"])

    def test_rate_limit_per_client(self):
        _, key = self.key(rate_limit_per_min=3)
        _, _, _, ident = self.target()
        path = f"/partner/activity-ids/{ident}"
        with mock.patch("apps.partners.services._minute", return_value=12345):
            remaining = [pget(key, path)["X-RateLimit-Remaining"] for _ in range(3)]
            self.assertEqual(remaining, ["2", "1", "0"])
            blocked = pget(key, path)
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked.json()["error"]["code"], "RATE_LIMITED")
            self.assertTrue(blocked["Retry-After"])
        with mock.patch("apps.partners.services._minute", return_value=12346):
            self.assertEqual(pget(key, path).status_code, 200)

    def test_expiry_and_ip_allowlist(self):
        cid, key = self.key(expires_in_days=1)
        _, _, _, ident = self.target()
        path = f"/partner/activity-ids/{ident}"
        self.assertEqual(pget(key, path).status_code, 200)
        ApiClient.objects.filter(pk=cid).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(pget(key, path).status_code, 401)
        _, blocked_key = self.key(client_name="Locked", allowed_ips=["10.0.0.0/8"])
        _, open_key = self.key(client_name="Local", allowed_ips=["127.0.0.1"])
        self.assertEqual(pget(blocked_key, path).status_code, 401)
        self.assertEqual(pget(open_key, path).status_code, 200)

    def test_failed_auth_attempts_are_throttled(self):
        _, _, _, ident = self.target()
        with mock.patch("apps.partners.authentication.FAIL_LIMIT_PER_MIN", 3), mock.patch("apps.partners.services._minute", return_value=999):
            codes = [pget("dcitp_" + "cd" * 4 + "." + "B" * 43, f"/partner/activity-ids/{ident}").status_code for _ in range(5)]
        self.assertEqual(codes, [401, 401, 401, 429, 429])

    def test_usage_counting_and_report(self):
        cid, key = self.key()
        _, _, _, ident = self.target()
        pget(key, f"/partner/activity-ids/{ident}")
        pget(key, f"/partner/activity-ids/{ident}")
        pget(key, "/partner/activity-ids/ACT-0000000000-1")  # 404 => خطا
        usage = self.admin.get(f"{BASE}/admin/api-clients/{cid}/usage").json()
        self.assertEqual((usage[0]["calls"], usage[0]["errors"]), (3, 1))
        self.assertEqual(self.admin.get(f"{BASE}/admin/api-clients").json()[0]["calls_today"], 3)
        summary = self.admin.get(f"{BASE}/admin/reports/summary").json()
        self.assertEqual(summary["api_clients"]["calls_last_30_days"], 3)
        self.assertEqual(summary["api_clients"]["by_status"], {"ACTIVE": 1})
