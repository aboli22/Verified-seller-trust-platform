from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.identity.tests.helpers import BASE, public_client, staff_client, submit_full_request
import shutil
import tempfile

SMS = "apps.accounts.tests.test_otp_flow.CaptureSms"


@override_settings(SMS_BACKEND=SMS)
class NotificationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        o = override_settings(DOCUMENT_STORAGE_ROOT=self.root)
        o.enable()
        self.addCleanup(o.disable)

    def _decide(self):
        user = public_client("09121111111")
        req_id, _, _ = submit_full_request(user)
        reviewer, _, _ = staff_client()
        reviewer.post(f"{BASE}/staff/verifications/{req_id}/claim")
        reviewer.post(f"{BASE}/staff/verifications/{req_id}/decision", {"decision": "APPROVE", "reason": "مدارک و چهره مطابقت دارد."}, format="json")
        return user

    def test_decision_creates_rendered_notification_and_read_flow(self):
        user = self._decide()
        self.assertEqual(user.get(f"{BASE}/notifications/unread-count").json()["unread"], 1)
        items = user.get(f"{BASE}/notifications").json()["results"]
        self.assertEqual(items[0]["type"], "VERIFICATION_DECIDED")
        self.assertIn("تأیید شد", items[0]["message"])
        self.assertEqual(user.post(f"{BASE}/notifications/{items[0]['id']}/read").status_code, 204)
        self.assertEqual(user.get(f"{BASE}/notifications/unread-count").json()["unread"], 0)
        self.assertEqual(user.get(f"{BASE}/notifications?unread=1").json()["results"], [])

    def test_users_cannot_read_or_mark_others_notifications(self):
        user = self._decide()
        other = public_client("09122222222")
        nid = user.get(f"{BASE}/notifications").json()["results"][0]["id"]
        self.assertEqual(other.get(f"{BASE}/notifications").json()["results"], [])
        other.post(f"{BASE}/notifications/{nid}/read")
        self.assertEqual(user.get(f"{BASE}/notifications/unread-count").json()["unread"], 1)  # دست‌نخورده
        self.assertEqual(user.post(f"{BASE}/notifications/read-all").json()["updated"], 1)
