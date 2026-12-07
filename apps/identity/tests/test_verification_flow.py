import shutil
import tempfile
from datetime import timedelta
from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import RoleCode, Session
from apps.audit.services import verify_chain
from apps.identity.models import Document, Person, PersonIdentityPrivate, VerificationRequest, VStatus
from apps.identity.storage import LocalPrivateStorage
from apps.workflow.models import StatusHistory

from .helpers import BASE, JPG, NID_A, NID_B, PASSWORD, PDF, PNG, staff_client, public_client, submit_full_request, upload

SMS = "apps.accounts.tests.test_otp_flow.CaptureSms"


@override_settings(SMS_BACKEND=SMS)
class VerificationFlowTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self._override = override_settings(DOCUMENT_STORAGE_ROOT=self.root)
        self._override.enable()
        self.addCleanup(self._override.disable)

    def test_happy_path_end_to_end(self):
        user = public_client("09121111111")
        req_id, doc_ids, code = submit_full_request(user)

        # اطلاعات هویتی در پایگاه داده فقط رمزنگاری‌شده است
        ident = PersonIdentityPrivate.objects.get()
        self.assertNotIn(NID_A, ident.national_id_enc)
        self.assertNotIn("علی", ident.legal_name_enc)
        self.assertEqual(len(ident.national_id_hash), 64)
        self.assertEqual(Person.objects.get().verification_status, VStatus.PENDING_VERIFICATION)

        reviewer, _, _ = staff_client()
        listing = reviewer.get(f"{BASE}/staff/verifications").json()
        self.assertEqual([r["id"] for r in listing["results"]], [req_id])
        self.assertNotIn("national_id", str(listing))  # فهرست اطلاعات هویتی ندارد

        self.assertEqual(reviewer.post(f"{BASE}/staff/verifications/{req_id}/claim").status_code, 200)
        detail = reviewer.get(f"{BASE}/staff/verifications/{req_id}").json()
        self.assertEqual(detail["identity"]["national_id"], NID_A)
        self.assertEqual(detail["liveness_code"], code)

        kinds = {d["kind"]: d["id"] for d in detail["documents"]}
        content = reviewer.get(f"{BASE}/staff/documents/{kinds['ID_CARD']}/content")
        self.assertEqual(content.status_code, 200)
        self.assertEqual(content.content, PNG)
        self.assertEqual(content["X-Content-Type-Options"], "nosniff")

        res = reviewer.post(f"{BASE}/staff/verifications/{req_id}/decision",
                            {"decision": "APPROVE", "reason": "مدارک و چهره مطابقت دارد."}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(Person.objects.get().verification_status, VStatus.VERIFIED)
        mine = user.get(f"{BASE}/verifications/{req_id}").json()
        self.assertEqual(mine["status"], "VERIFIED")
        self.assertTrue(StatusHistory.objects.filter(entity_type="person", to_status="VERIFIED").exists())
        ok, bad = verify_chain()
        self.assertTrue(ok, bad)

    def test_my_verification_requests_listing(self):
        a = public_client("09121111111")
        req_id, _, _ = submit_full_request(a)
        rows = a.get(f"{BASE}/verifications/mine").json()
        self.assertEqual([r["id"] for r in rows], [req_id])
        self.assertEqual(rows[0]["status"], "PENDING_VERIFICATION")
        self.assertEqual(public_client("09122222222").get(f"{BASE}/verifications/mine").json(), [])

    @override_settings(DOCUMENT_RETENTION_DAYS=30)
    def test_documents_purged_after_retention_but_never_while_request_open(self):
        user = public_client("09121111111")
        req_id, _, _ = submit_full_request(user)
        Document.objects.update(retention_until=timezone.now() - timedelta(days=1))   # حتی با مهلت گذشته
        call_command("purge_documents", stdout=StringIO())
        self.assertEqual(Document.objects.filter(deleted_at__isnull=True).count(), 2)  # درخواست باز است: حذف نمی‌شود

        reviewer, _, _ = staff_client()
        reviewer.post(f"{BASE}/staff/verifications/{req_id}/claim")
        reviewer.post(f"{BASE}/staff/verifications/{req_id}/decision", {"decision": "APPROVE", "reason": "مدارک و چهره مطابقت دارد."}, format="json")
        docs = list(Document.objects.all())
        self.assertTrue(all(d.retention_until > timezone.now() + timedelta(days=29) for d in docs))   # پس از تصمیم، مهلت ثبت شد
        call_command("purge_documents", stdout=StringIO())
        self.assertEqual(Document.objects.filter(deleted_at__isnull=True).count(), 2)  # هنوز مهلت نرسیده

        Document.objects.update(retention_until=timezone.now() - timedelta(days=1))
        call_command("purge_documents", stdout=StringIO())
        self.assertEqual(Document.objects.filter(deleted_at__isnull=True).count(), 0)
        for d in docs:
            with self.assertRaises(FileNotFoundError):
                LocalPrivateStorage().read(d.storage_key)   # فایل واقعاً از دیسک حذف شده است
        self.assertEqual(Document.objects.count(), 2)        # فراداده برای ممیزی می‌ماند

    def test_invalid_national_id_and_duplicate_identity(self):
        a = public_client("09121111111")
        a.put(f"{BASE}/persons/me", {"person_type": "NATURAL", "display_name": "الف"}, format="json")
        bad = a.put(f"{BASE}/persons/me/identity", {"legal_name": "الف الفی", "national_id": "1111111111"}, format="json")
        self.assertEqual(bad.json()["error"]["code"], "INVALID_NATIONAL_ID")
        self.assertEqual(a.put(f"{BASE}/persons/me/identity", {"legal_name": "الف الفی", "national_id": NID_A}, format="json").status_code, 200)

        b = public_client("09122222222")
        b.put(f"{BASE}/persons/me", {"person_type": "NATURAL", "display_name": "بهرام"}, format="json")
        dup = b.put(f"{BASE}/persons/me/identity", {"legal_name": "ب بی", "national_id": NID_A}, format="json")
        self.assertEqual(dup.status_code, 409)
        self.assertEqual(dup.json()["error"]["code"], "IDENTITY_CONFLICT")
        self.assertEqual(b.put(f"{BASE}/persons/me/identity", {"legal_name": "ب بی", "national_id": NID_B}, format="json").status_code, 200)

    def test_upload_validation(self):
        c = public_client("09121111111")
        self.assertEqual(upload(c, "ID_CARD", b"MZ\x90\x00 not allowed").status_code, 415)
        self.assertEqual(upload(c, "ID_CARD", b"<html><script>x</script>", "x.pdf").status_code, 415)
        self.assertEqual(upload(c, "ID_CARD", PDF).status_code, 201)
        self.assertEqual(upload(c, "ID_CARD", b"%PDF-" + b"x" * 100, "a.pdf").status_code, 201)
        with override_settings(DOCUMENT_MAX_BYTES=50):
            self.assertEqual(upload(c, "ID_CARD", PNG).status_code, 413)

    def test_missing_documents_and_liveness_reuse(self):
        c = public_client("09121111111")
        c.put(f"{BASE}/persons/me", {"person_type": "NATURAL", "display_name": "الف"}, format="json")
        c.put(f"{BASE}/persons/me/identity", {"legal_name": "الف الفی", "national_id": NID_A}, format="json")
        d1 = upload(c, "ID_CARD", PNG).json()["id"]
        ch = c.post(f"{BASE}/verifications/liveness-challenge").json()
        res = c.post(f"{BASE}/verifications", {"document_ids": [d1], "liveness_id": ch["id"]}, format="json")
        self.assertEqual(res.json()["error"]["code"], "MISSING_DOCUMENTS")
        d2 = upload(c, "FACE_MEDIA", JPG).json()["id"]
        ok = c.post(f"{BASE}/verifications", {"document_ids": [d1, d2], "liveness_id": ch["id"]}, format="json")
        self.assertEqual(ok.status_code, 201)

    def test_users_cannot_use_others_documents_or_requests(self):
        a = public_client("09121111111")
        req_id, doc_ids, _ = submit_full_request(a)
        b = public_client("09122222222")
        self.assertEqual(b.get(f"{BASE}/verifications/{req_id}").status_code, 404)
        b.put(f"{BASE}/persons/me", {"person_type": "NATURAL", "display_name": "بهرام"}, format="json")
        b.put(f"{BASE}/persons/me/identity", {"legal_name": "ب بی", "national_id": NID_B}, format="json")
        ch = b.post(f"{BASE}/verifications/liveness-challenge").json()
        res = b.post(f"{BASE}/verifications", {"document_ids": doc_ids, "liveness_id": ch["id"]}, format="json")
        self.assertEqual(res.json()["error"]["code"], "DOCUMENT_INVALID")

    def test_staff_endpoints_closed_to_public_and_anonymous(self):
        a = public_client("09121111111")
        req_id, _, _ = submit_full_request(a)
        self.assertEqual(a.get(f"{BASE}/staff/verifications").status_code, 403)
        self.assertEqual(a.post(f"{BASE}/staff/verifications/{req_id}/claim").status_code, 403)
        self.assertEqual(APIClient().get(f"{BASE}/staff/verifications").status_code, 401)

    def test_only_assigned_reviewer_can_see_private_data(self):
        a = public_client("09121111111")
        req_id, doc_ids, _ = submit_full_request(a)
        r1, _, _ = staff_client("r1@example.com", "09120000001")
        r2, _, _ = staff_client("r2@example.com", "09120000002")
        self.assertEqual(r1.get(f"{BASE}/staff/verifications/{req_id}").status_code, 403)  # هنوز ارجاع نشده
        r1.post(f"{BASE}/staff/verifications/{req_id}/claim")
        self.assertEqual(r2.post(f"{BASE}/staff/verifications/{req_id}/claim").status_code, 409)
        self.assertEqual(r2.get(f"{BASE}/staff/verifications/{req_id}").status_code, 403)
        self.assertEqual(r2.get(f"{BASE}/staff/documents/{doc_ids[0]}/content").status_code, 404)
        self.assertEqual(r2.post(f"{BASE}/staff/verifications/{req_id}/decision",
                                 {"decision": "APPROVE", "reason": "تلاش بدون ارجاع هم رد شود"}, format="json").status_code, 403)

    def test_reviewer_cannot_review_own_request(self):
        r, user, _ = staff_client()
        person = Person.objects.create(user=user, person_type="NATURAL", display_name="کارمند",
                                       verification_status=VStatus.PENDING_VERIFICATION)
        from django.utils import timezone
        req = VerificationRequest.objects.create(person=person, submitted_at=timezone.now())
        res = r.post(f"{BASE}/staff/verifications/{req.id}/claim")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "SELF_REVIEW_FORBIDDEN")

    def test_decision_requires_reason_and_request_info_cycle(self):
        a = public_client("09121111111")
        req_id, doc_ids, _ = submit_full_request(a)
        r, _, _ = staff_client()
        r.post(f"{BASE}/staff/verifications/{req_id}/claim")
        short = r.post(f"{BASE}/staff/verifications/{req_id}/decision", {"decision": "REJECT", "reason": "کم"}, format="json")
        self.assertEqual(short.json()["error"]["code"], "REASON_REQUIRED")
        res = r.post(f"{BASE}/staff/verifications/{req_id}/decision",
                     {"decision": "REQUEST_INFO", "reason": "تصویر کارت ملی واضح نیست."}, format="json")
        self.assertEqual(res.json()["status"], "NEEDS_MORE_INFO")
        mine = a.get(f"{BASE}/verifications/{req_id}").json()
        self.assertIn("واضح نیست", mine["decision_reason"])  # دلیل برای کاربر قابل نمایش است
        new_doc = upload(a, "ID_CARD", PNG).json()["id"]
        sup = a.post(f"{BASE}/verifications/{req_id}/supplement", {"document_ids": [new_doc], "note": "تصویر جدید"}, format="json")
        self.assertEqual(sup.json()["status"], "PENDING_VERIFICATION")
        again = r.post(f"{BASE}/staff/verifications/{req_id}/decision",
                       {"decision": "REJECT", "reason": "هنوز مغایرت وجود دارد."}, format="json")
        self.assertEqual(again.json()["status"], "REJECTED")
        self.assertEqual(Person.objects.get().verification_status, VStatus.REJECTED)
        # هر تغییر وضعیت در تاریخچه با دلیل ثبت شده است
        self.assertGreaterEqual(StatusHistory.objects.filter(entity_type="verification").count(), 3)

    def test_locked_identity_cannot_be_edited_while_pending(self):
        a = public_client("09121111111")
        submit_full_request(a)
        res = a.put(f"{BASE}/persons/me/identity", {"legal_name": "تغییر", "national_id": NID_A}, format="json")
        self.assertEqual(res.json()["error"]["code"], "PERSON_LOCKED")


@override_settings(SMS_BACKEND=SMS)
class StaffLoginTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_wrong_password_generic_and_lockout(self):
        staff_client()  # ایجاد کاربر
        c = APIClient()
        for _ in range(5):
            cache.clear()
            res = c.post(f"{BASE}/auth/staff/login", {"email": "reviewer@example.com", "password": "wrong-password-1"}, format="json")
            self.assertEqual(res.status_code, 401)
        cache.clear()
        locked = c.post(f"{BASE}/auth/staff/login", {"email": "reviewer@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(locked.status_code, 401)  # حتی با رمز درست، تا پایان قفل
        unknown = c.post(f"{BASE}/auth/staff/login", {"email": "nobody@example.com", "password": "x" * 12}, format="json")
        self.assertEqual(unknown.json()["error"]["code"], locked.json()["error"]["code"])

    def test_mfa_wrong_code_and_replay(self):
        c, user, secret = staff_client()
        from apps.accounts import totp
        cache.clear()
        c2 = APIClient()
        token = c2.post(f"{BASE}/auth/staff/login", {"email": "reviewer@example.com", "password": PASSWORD}, format="json").json()["mfa_token"]
        wrong = c2.post(f"{BASE}/auth/staff/mfa", {"mfa_token": token, "code": "000000"}, format="json")
        self.assertEqual(wrong.status_code, 401)
        # همان کد TOTP که در staff_client مصرف شد نباید دوباره پذیرفته شود
        replay = c2.post(f"{BASE}/auth/staff/mfa", {"mfa_token": token, "code": totp.code_for(secret)}, format="json")
        self.assertEqual(replay.status_code, 401)

    def test_staff_session_is_mfa_verified_and_public_session_is_not(self):
        _, user, _ = staff_client()
        self.assertIsNotNone(Session.objects.get(user=user).mfa_verified_at)
        public_client("09123333333")
        pub = Session.objects.exclude(user=user).get()
        self.assertIsNone(pub.mfa_verified_at)

    def test_mfa_token_cannot_be_used_as_access_token(self):
        staff_client()
        cache.clear()
        c = APIClient()
        token = c.post(f"{BASE}/auth/staff/login", {"email": "reviewer@example.com", "password": PASSWORD}, format="json").json()["mfa_token"]
        res = c.get(f"{BASE}/me", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(res.status_code, 401)
