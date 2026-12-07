import json

from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import RoleCode
from apps.activity.tests.helpers import verified_owner, verify_website
from apps.audit.models import AuditLog
from apps.identity.tests.helpers import BASE, public_client, staff_client

SMS = "apps.accounts.tests.test_otp_flow.CaptureSms"


@override_settings(SMS_BACKEND=SMS)
class ReportTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_access_control(self):
        pub = public_client("09121111111")
        self.assertEqual(pub.get(f"{BASE}/admin/reports/summary").status_code, 403)
        self.assertEqual(APIClient().get(f"{BASE}/admin/audit-logs").status_code, 401)
        idr, _, _ = staff_client("idr@example.com", "09120000021", RoleCode.ID_REVIEWER)
        self.assertEqual(idr.get(f"{BASE}/admin/reports/summary").status_code, 403)
        aud, _, _ = staff_client("aud@example.com", "09120000022", RoleCode.AUDITOR)
        self.assertEqual(aud.get(f"{BASE}/admin/audit-logs/verify").status_code, 403)  # فقط مدیر

    def test_summary_counts_and_no_personal_data(self):
        c, user, biz = verified_owner("09121111111")
        verify_website(c, biz, "shop-a.ir")
        aud, _, _ = staff_client("aud@example.com", "09120000022", RoleCode.AUDITOR)
        res = aud.get(f"{BASE}/admin/reports/summary")
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertEqual(body["persons_by_verification_status"], {"VERIFIED": 1})
        self.assertEqual(body["businesses"]["total"], 1)
        self.assertEqual(body["digital_accounts_by_status"], {"VERIFIED": 1})
        self.assertEqual(body["complaints"]["open"], 0)
        raw = json.dumps(body, ensure_ascii=False, default=str)
        for secret in [user.phone, "09121111111", "shop-a.ir", str(user.id)]:
            self.assertNotIn(secret, raw)

    def test_audit_list_filters_and_self_audit(self):
        verified_owner("09121111111")
        admin, admin_user, _ = staff_client("admin@example.com", "09120000023", RoleCode.ADMIN)
        res = admin.get(f"{BASE}/admin/audit-logs?action_prefix=business.")
        self.assertEqual(res.status_code, 200, res.content)
        actions = {r["action"] for r in res.json()["results"]}
        self.assertEqual(actions, {"business.created"})
        self.assertTrue(AuditLog.objects.filter(action="audit.viewed", actor_id=admin_user.id).exists())  # مشاهده ممیزی هم ممیزی می‌شود
        self.assertEqual(admin.get(f"{BASE}/admin/audit-logs?actor_id=zzz").status_code, 400)
        self.assertEqual(admin.get(f"{BASE}/admin/audit-logs?from=not-a-date").status_code, 400)
        page = admin.get(f"{BASE}/admin/audit-logs?page_size=2").json()["results"]
        self.assertLessEqual(len(page), 2)

    def test_chain_verification_detects_tampering(self):
        verified_owner("09121111111")
        admin, _, _ = staff_client("admin@example.com", "09120000023", RoleCode.ADMIN)
        self.assertTrue(admin.get(f"{BASE}/admin/audit-logs/verify").json()["ok"])
        first = AuditLog.objects.order_by("id").first()
        with connection.cursor() as cur:  # دور زدن لایه ORM (روی دیتابیس تست تریگر نصب نیست)
            cur.execute("UPDATE audit_logs SET action = 'tampered' WHERE id = %s", [first.id])
        res = admin.get(f"{BASE}/admin/audit-logs/verify").json()
        self.assertFalse(res["ok"])
        self.assertEqual(res["first_bad_id"], first.id)
