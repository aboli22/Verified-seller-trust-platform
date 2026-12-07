import json
import re
import shutil
import tempfile
import uuid
from datetime import timedelta

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import RoleCode
from apps.activity.models import ActivityID
from apps.activity.tests.helpers import verified_owner, verify_website
from apps.audit.services import verify_chain
from apps.complaints.models import Complaint
from apps.complaints.services import close_decided
from apps.identity.tests.helpers import BASE, PNG, public_client, staff_client, upload

SMS = "apps.accounts.tests.test_otp_flow.CaptureSms"
REF_RE = re.compile(r"^CMP-[0-9A-HJKMNP-TV-Z]{12}$")
TRACK_KEYS = {"reference_number", "status", "created_at", "updated_at"}
DESC = "پول را پرداخت کردم ولی کالا ارسال نشد و پاسخی نمی‌دهند."
REASON = "بررسی مستندات انجام شد و نتیجه به شرح زیر ثبت می‌شود."


def issue(c, biz):
    res = c.post(f"{BASE}/businesses/{biz}/activity-id")
    assert res.status_code == 201, res.content
    return res.json()["identifier"]


def active_target(phone="09121111111", domain="shop-a.ir"):
    c, user, biz = verified_owner(phone)
    verify_website(c, biz, domain)
    return c, user, biz, issue(c, biz)


def submit(client, ident, **extra):
    body = {"category": "NON_DELIVERY", "description": DESC, "identifier": ident}
    body.update(extra)
    return client.post(f"{BASE}/complaints", body, format="json")


def case_staff(n=1, role=RoleCode.CASE_REVIEWER):
    return staff_client(f"case{n}@example.com", f"0912000001{n}", role)[0]


@override_settings(SMS_BACKEND=SMS, CAPTCHA_ENABLED=False)
class ComplaintBase(APITestCase):
    def setUp(self):
        cache.clear()
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        o = override_settings(DOCUMENT_STORAGE_ROOT=self.root)
        o.enable()
        self.addCleanup(o.disable)

    def investigating(self, ident, reporter=None, staff=None):
        """شکایت ثبت‌شده را تا مرحله «در حال رسیدگی» جلو می‌برد. خروجی: (ref, id, staff)"""
        rep = reporter or public_client("09125555555")
        ref = submit(rep, ident).json()["reference_number"]
        staff = staff or case_staff(1)
        cid = str(Complaint.objects.get(reference_number=ref).id)
        self.assertEqual(staff.post(f"{BASE}/staff/complaints/{cid}/triage", {"outcome": "ACCEPT", "reason": REASON}, format="json").status_code, 200)
        self.assertEqual(staff.post(f"{BASE}/staff/complaints/{cid}/start").status_code, 200)
        return ref, cid, staff, rep


class SubmitTests(ComplaintBase):
    def test_anonymous_complaint_tracking_is_status_only_and_contact_encrypted(self):
        owner, _, _, ident = active_target()
        res = submit(APIClient(), ident.lower(), contact="09120001122")
        self.assertEqual(res.status_code, 201, res.content)
        ref = res.json()["reference_number"]
        self.assertRegex(ref, REF_RE)
        self.assertNotIn("09120001122", Complaint.objects.get().reporter_contact_enc)
        self.assertEqual(set(APIClient().get(f"{BASE}/complaints/{ref}").json()), TRACK_KEYS)
        self.assertEqual(set(public_client("09126666666").get(f"{BASE}/complaints/{ref}").json()), TRACK_KEYS)  # غیرطرف
        # طرف گزارش‌شده تا ارزیابی کارشناس چیزی نمی‌بیند
        self.assertEqual(set(owner.get(f"{BASE}/complaints/{ref}").json()), TRACK_KEYS)
        self.assertEqual(owner.get(f"{BASE}/complaints/mine").json(), [])
        self.assertEqual(owner.get(f"{BASE}/notifications/unread-count").json()["unread"], 0)

    def test_unknown_references_and_validation(self):
        _, _, _, ident = active_target()
        self.assertEqual(APIClient().get(f"{BASE}/complaints/CMP-AAAAAAAAAAAA").status_code, 404)
        self.assertEqual(APIClient().get(f"{BASE}/complaints/garbage").status_code, 404)
        c = APIClient()
        self.assertEqual(c.post(f"{BASE}/complaints", {"category": "FRAUD", "description": DESC}, format="json").json()["error"]["code"], "TARGET_REQUIRED")
        self.assertEqual(submit(c, "ACT-0000000000-1").json()["error"]["code"], "TARGET_NOT_FOUND")
        self.assertEqual(submit(c, ident, description="کوتاه").json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(submit(c, ident, document_ids=[str(uuid.uuid4())]).json()["error"]["code"], "LOGIN_REQUIRED_FOR_EVIDENCE")
        self.assertEqual(Complaint.objects.count(), 0)

    def test_target_by_page_registered_or_not(self):
        _, _, biz, _ = active_target()
        rep = public_client("09125555555")
        a = rep.post(f"{BASE}/complaints", {"category": "FRAUD", "description": DESC, "platform": "WEBSITE", "handle": "https://www.shop-a.ir"}, format="json")
        b = rep.post(f"{BASE}/complaints", {"category": "COPIED_CERTIFICATE", "description": DESC, "platform": "INSTAGRAM", "handle": "@Fake.Shop"}, format="json")
        self.assertEqual((a.status_code, b.status_code), (201, 201))
        ca, cb = Complaint.objects.get(reference_number=a.json()["reference_number"]), Complaint.objects.get(reference_number=b.json()["reference_number"])
        self.assertEqual(str(ca.target_business_id), biz)
        self.assertIsNone(cb.target_business_id)  # صفحه ثبت‌نشده: هیچ کسب‌وکاری درگیر نمی‌شود
        self.assertEqual((cb.target_platform, cb.target_handle, cb.priority), ("INSTAGRAM", "fake.shop", "HIGH"))

    def test_self_complaint_and_open_limit(self):
        owner, _, _, ident = active_target()
        self.assertEqual(submit(owner, ident).json()["error"]["code"], "SELF_COMPLAINT")
        rep = public_client("09125555555")
        for _ in range(3):
            self.assertEqual(submit(rep, ident).status_code, 201)
        res = submit(rep, ident)
        self.assertEqual(res.status_code, 429)
        self.assertEqual(res.json()["error"]["code"], "RATE_LIMITED")

    def test_evidence_at_submit_visible_only_to_assigned_reviewer(self):
        _, _, _, ident = active_target()
        rep = public_client("09125555555")
        doc = upload(rep, "COMPLAINT_EVIDENCE", PNG).json()["id"]
        ref = submit(rep, ident, document_ids=[doc]).json()["reference_number"]
        cid = str(Complaint.objects.get(reference_number=ref).id)
        c1, c2 = case_staff(1), case_staff(2)
        c1.post(f"{BASE}/staff/complaints/{cid}/triage", {"outcome": "ACCEPT", "reason": REASON}, format="json")
        detail = c1.get(f"{BASE}/staff/complaints/{cid}").json()
        self.assertEqual([e["party"] for e in detail["evidence"]], ["REPORTER"])
        self.assertEqual(c1.get(f"{BASE}/staff/complaints/{cid}/evidence/{doc}/content").content, PNG)
        self.assertEqual(c2.get(f"{BASE}/staff/complaints/{cid}/evidence/{doc}/content").status_code, 403)
        self.assertEqual(rep.get(f"{BASE}/staff/complaints/{cid}").status_code, 403)


class WorkflowTests(ComplaintBase):
    def test_full_flow_with_suspension_and_party_visibility(self):
        owner, _, biz, ident = active_target()
        rep = public_client("09125555555")
        ref = submit(rep, ident).json()["reference_number"]
        c1, c2 = case_staff(1), case_staff(2)
        queue = c1.get(f"{BASE}/staff/complaints").json()
        cid = queue["results"][0]["id"]
        self.assertEqual(c1.post(f"{BASE}/staff/complaints/{cid}/triage", {"outcome": "ACCEPT", "reason": REASON}, format="json").json()["status"], "TRIAGED")

        # طرف گزارش‌شده حالا خبردار و ذی‌نفع است؛ هویت گزارش‌دهنده را نمی‌بیند
        notes = owner.get(f"{BASE}/notifications").json()["results"]
        self.assertTrue(any(n["type"] == "COMPLAINT_AGAINST_YOU" and ref in n["message"] for n in notes))
        view = owner.get(f"{BASE}/complaints/{ref}").json()
        self.assertEqual(view["my_role"], "TARGET")
        self.assertNotIn("09125555555", json.dumps(view))
        self.assertEqual(len(owner.get(f"{BASE}/complaints/mine").json()), 1)

        c1.post(f"{BASE}/staff/complaints/{cid}/start")
        # شکایت به‌تنهایی وضعیت عمومی را تغییر نمی‌دهد
        self.assertEqual(APIClient().get(f"{BASE}/activity-ids/{ident}").json()["status"], "ACTIVE")

        # درخواست مستندات از طرف گزارش‌شده
        res = c1.post(f"{BASE}/staff/complaints/{cid}/request-info", {"party": "TARGET", "note": "لطفاً مدرک ارسال کالا را ارائه دهید."}, format="json")
        self.assertEqual(res.json()["status"], "WAITING_FOR_EVIDENCE")
        doc = upload(owner, "COMPLAINT_EVIDENCE", PNG).json()["id"]
        res = owner.post(f"{BASE}/complaints/{ref}/response", {"text": "رسید ارسال پیوست شده است و درخواست بررسی دارم.", "document_ids": [doc]}, format="json")
        self.assertEqual(res.json()["status"], "UNDER_INVESTIGATION")

        # گزارش‌دهنده پاسخ و درخواست‌های طرف مقابل را نمی‌بیند
        types = [a["type"] for a in rep.get(f"{BASE}/complaints/{ref}").json()["actions"]]
        self.assertNotIn("PARTY_RESPONSE", types)
        self.assertNotIn("INFO_REQUESTED", types)
        detail = c1.get(f"{BASE}/staff/complaints/{cid}").json()
        self.assertIn("PARTY_RESPONSE", [a["type"] for a in detail["actions"]])
        self.assertEqual([e["party"] for e in detail["evidence"]], ["TARGET"])
        self.assertEqual(c2.get(f"{BASE}/staff/complaints/{cid}").status_code, 403)  # به کارشناس دیگر ارجاع شده
        self.assertEqual(c2.post(f"{BASE}/staff/complaints/{cid}/decision", {"outcome": "UPHELD", "reason": REASON, "summary": "خلاصه تصمیم"}, format="json").status_code, 403)

        c1.post(f"{BASE}/staff/complaints/{cid}/note", {"text": "یادداشت داخلی: الگوی تکراری دیده شد."}, format="json")
        res = c1.post(f"{BASE}/staff/complaints/{cid}/decision", {
            "outcome": "UPHELD", "reason": "مدارک ارائه‌شده با ادعای گزارش‌دهنده تطابق ندارد و تخلف احراز شد.",
            "summary": "شکایت وارد تشخیص داده شد و شناسه موقتاً تعلیق شد.", "action": "SUSPEND", "scope": "نمایش عمومی"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["status"], "DECIDED")
        self.assertEqual(ActivityID.objects.get().status, "SUSPENDED")
        self.assertEqual(APIClient().get(f"{BASE}/activity-ids/{ident}").json()["status"], "SUSPENDED")

        for client in (rep, owner):
            v = client.get(f"{BASE}/complaints/{ref}").json()
            self.assertEqual(v["outcome"], "UPHELD")
            self.assertIn("تعلیق", v["summary"])
            raw = json.dumps(v, ensure_ascii=False)
            self.assertNotIn("تطابق ندارد", raw)      # دلیل داخلی
            self.assertNotIn("یادداشت داخلی", raw)    # یادداشت داخلی
        self.assertTrue(any(n["type"] == "COMPLAINT_DECIDED" for n in rep.get(f"{BASE}/notifications").json()["results"]))
        self.assertTrue(any(n["type"] == "ACTIVITY_STATUS_CHANGED" for n in owner.get(f"{BASE}/notifications").json()["results"]))
        ok, bad = verify_chain()
        self.assertTrue(ok, bad)

    def test_decision_rules(self):
        _, _, _, ident = active_target()
        ref, cid, c1, _ = self.investigating(ident)
        url = f"{BASE}/staff/complaints/{cid}/decision"
        err = lambda body: c1.post(url, body, format="json")
        base = {"outcome": "UPHELD", "reason": REASON, "summary": "خلاصه تصمیم برای طرف‌ها"}
        self.assertEqual(err({**base, "reason": "کوتاه"}).json()["error"]["code"], "REASON_REQUIRED")
        self.assertEqual(err({**base, "outcome": "NOT_UPHELD", "action": "SUSPEND", "scope": "x"}).json()["error"]["code"], "ACTION_REQUIRES_UPHELD")
        self.assertEqual(err({**base, "action": "REVOKE"}).json()["error"]["code"], "ADMIN_REQUIRED")
        self.assertEqual(err({**base, "action": "SUSPEND"}).json()["error"]["code"], "SCOPE_REQUIRED")
        self.assertEqual(Complaint.objects.get().status, "UNDER_INVESTIGATION")  # خطا، هیچ اثری باقی نگذاشت
        self.assertEqual(ActivityID.objects.get().status, "ACTIVE")
        ok = err({**base, "outcome": "NOT_UPHELD"})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ActivityID.objects.get().status, "ACTIVE")
        self.assertEqual(err({**base, "outcome": "NOT_UPHELD"}).status_code, 409)  # تصمیم دوباره ممکن نیست

    def test_admin_can_revoke(self):
        _, _, _, ident = active_target()
        admin = case_staff(3, RoleCode.ADMIN)
        ref, cid, _, _ = self.investigating(ident, staff=admin)
        res = admin.post(f"{BASE}/staff/complaints/{cid}/decision", {
            "outcome": "UPHELD", "reason": "تخلف تکراری و مستند احراز شد؛ لغو شناسه ضروری است.",
            "summary": "شکایت وارد تشخیص داده شد و شناسه لغو شد.", "action": "REVOKE"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(ActivityID.objects.get().status, "REVOKED")

    def test_close_invalid_hidden_from_target(self):
        owner, _, _, ident = active_target()
        rep = public_client("09125555555")
        ref = submit(rep, ident).json()["reference_number"]
        cid = str(Complaint.objects.get().id)
        c1 = case_staff(1)
        res = c1.post(f"{BASE}/staff/complaints/{cid}/triage", {"outcome": "CLOSE_INVALID", "reason": "شکایت تکراری و بدون مستند است."}, format="json")
        self.assertEqual(res.json()["status"], "CLOSED")
        self.assertEqual(rep.get(f"{BASE}/complaints/{ref}").json()["outcome"], "INVALID")
        self.assertEqual(set(owner.get(f"{BASE}/complaints/{ref}").json()), TRACK_KEYS)
        self.assertEqual(owner.get(f"{BASE}/complaints/mine").json(), [])
        self.assertEqual(owner.get(f"{BASE}/notifications/unread-count").json()["unread"], 0)

    def test_staff_endpoints_closed_to_non_staff(self):
        _, _, _, ident = active_target()
        rep = public_client("09125555555")
        submit(rep, ident)
        self.assertEqual(rep.get(f"{BASE}/staff/complaints").status_code, 403)
        self.assertEqual(APIClient().get(f"{BASE}/staff/complaints").status_code, 401)
        idr, _, _ = staff_client("idr@example.com", "09120000077", RoleCode.ID_REVIEWER)
        self.assertEqual(idr.get(f"{BASE}/staff/complaints").status_code, 403)


class AppealTests(ComplaintBase):
    def decided(self):
        owner, _, _, ident = active_target()
        ref, cid, c1, rep = self.investigating(ident)
        res = c1.post(f"{BASE}/staff/complaints/{cid}/decision", {"outcome": "NOT_UPHELD", "reason": REASON, "summary": "شکایت وارد تشخیص داده نشد."}, format="json")
        self.assertEqual(res.status_code, 200)
        return owner, rep, ref, cid, c1

    def test_appeal_requires_fresh_reviewer_and_one_per_party(self):
        owner, rep, ref, cid, c1 = self.decided()
        long_reason = "با تصمیم مخالفم و مستندات جدیدی دارم که بررسی نشده است."
        self.assertEqual(rep.post(f"{BASE}/complaints/{ref}/appeal", {"reason": "کوتاه"}, format="json").json()["error"]["code"], "REASON_REQUIRED")
        self.assertEqual(rep.post(f"{BASE}/complaints/{ref}/appeal", {"reason": long_reason}, format="json").status_code, 201)
        self.assertEqual(Complaint.objects.get().status, "APPEALED")
        self.assertEqual(rep.post(f"{BASE}/complaints/{ref}/appeal", {"reason": long_reason}, format="json").json()["error"]["code"], "APPEAL_NOT_ALLOWED")
        self.assertEqual(c1.get(f"{BASE}/staff/appeals").json(), [])  # رسیدگی‌کننده اولیه اعتراض را نمی‌بیند
        c2 = case_staff(2)
        appeals = c2.get(f"{BASE}/staff/appeals").json()
        aid = appeals[0]["id"]
        self.assertEqual(c2.get(f"{BASE}/staff/complaints/{cid}").status_code, 200)   # کارشناس اعتراض می‌تواند پرونده را ببیند
        self.assertEqual(c2.post(f"{BASE}/staff/complaints/{cid}/start").status_code, 403)  # ولی هنوز پرونده را در اختیار ندارد
        denied = c1.post(f"{BASE}/staff/appeals/{aid}/decision", {"decision": "REJECT", "reason": REASON + " دوباره"}, format="json")
        self.assertEqual(denied.status_code, 403)
        res = c2.post(f"{BASE}/staff/appeals/{aid}/decision", {"decision": "REJECT", "reason": "تصمیم اولیه مستند و درست بوده است؛ ابقا شد."}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(Complaint.objects.get().status, "DECIDED")
        # گزارش‌دهنده دوباره نمی‌تواند اعتراض کند؛ طرف مقابل هنوز می‌تواند
        self.assertFalse(rep.get(f"{BASE}/complaints/{ref}").json()["appeal"]["can_appeal"])
        self.assertTrue(owner.get(f"{BASE}/complaints/{ref}").json()["appeal"]["can_appeal"])

    def test_accepted_appeal_reopens_with_new_assignee(self):
        owner, rep, ref, cid, c1 = self.decided()
        owner.post(f"{BASE}/complaints/{ref}/appeal", {"reason": "مستندات ارسال کالا در بررسی اولیه لحاظ نشده است."}, format="json")
        c2 = case_staff(2)
        aid = c2.get(f"{BASE}/staff/appeals").json()[0]["id"]
        res = c2.post(f"{BASE}/staff/appeals/{aid}/decision", {"decision": "ACCEPT", "reason": "مستندات جدید معتبر است و باید بازبینی شود."}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        c = Complaint.objects.get()
        self.assertEqual(c.status, "UNDER_INVESTIGATION")
        self.assertEqual(c.assigned_to.email, "case2@example.com")
        self.assertEqual(c2.get(f"{BASE}/staff/complaints/{cid}").status_code, 200)
        self.assertEqual(c1.get(f"{BASE}/staff/complaints/{cid}").status_code, 403)

    def test_appeal_window_and_auto_close(self):
        owner, rep, ref, cid, c1 = self.decided()
        Complaint.objects.update(decided_at=timezone.now() - timedelta(days=20))
        res = rep.post(f"{BASE}/complaints/{ref}/appeal", {"reason": "اعتراض دیرهنگام بدون رعایت مهلت قانونی ثبت می‌شود."}, format="json")
        self.assertEqual(res.json()["error"]["code"], "APPEAL_NOT_ALLOWED")
        self.assertEqual(close_decided(), 1)
        self.assertEqual(Complaint.objects.get().status, "CLOSED")
        self.assertTrue(any(n["type"] == "COMPLAINT_CLOSED" for n in rep.get(f"{BASE}/notifications").json()["results"]))
        self.assertEqual(close_decided(), 0)

    def test_open_appeal_blocks_auto_close(self):
        owner, rep, ref, cid, c1 = self.decided()
        rep.post(f"{BASE}/complaints/{ref}/appeal", {"reason": "با تصمیم مخالفم و مستندات جدیدی دارم که بررسی نشده است."}, format="json")
        Complaint.objects.update(decided_at=timezone.now() - timedelta(days=20))
        self.assertEqual(close_decided(), 0)


def solve_py(ch):
    import hashlib
    from apps.core.captcha import leading_zero_bits
    n = 0
    while leading_zero_bits(hashlib.sha256(f"{ch['salt']}:{n}".encode()).digest()) < ch["bits"]:
        n += 1
    return {**ch, "nonce": n}


@override_settings(SMS_BACKEND=SMS, CAPTCHA_ENABLED=True, CAPTCHA_BITS=8)
class CaptchaTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_anonymous_needs_valid_one_time_captcha_but_members_do_not(self):
        _, _, _, ident = active_target()
        anon = APIClient()
        self.assertEqual(submit(anon, ident).json()["error"]["code"], "CAPTCHA_FAILED")
        ch = anon.get(f"{BASE}/captcha/challenge").json()
        self.assertEqual(set(ch), {"salt", "bits", "exp", "sig"})
        self.assertEqual(ch["bits"], 8)
        sol = solve_py(ch)
        self.assertEqual(submit(anon, ident, captcha=sol).status_code, 201)
        self.assertEqual(submit(anon, ident, captcha=sol).json()["error"]["code"], "CAPTCHA_FAILED")   # بازپخش
        sol2 = solve_py(anon.get(f"{BASE}/captcha/challenge").json())
        bad = dict(sol2, nonce=sol2["nonce"] + 1)
        import hashlib
        from apps.core.captcha import leading_zero_bits
        while leading_zero_bits(hashlib.sha256(f"{bad['salt']}:{bad['nonce']}".encode()).digest()) >= 8:
            bad["nonce"] += 1
        self.assertEqual(submit(anon, ident, captcha=bad).json()["error"]["code"], "CAPTCHA_FAILED")
        self.assertEqual(Complaint.objects.count(), 1)
        member = public_client("09125555555")
        self.assertEqual(submit(member, ident).status_code, 201)   # کاربر وارد شده نیازی به کپچا ندارد

    def test_health_endpoint(self):
        res = APIClient().get(f"{BASE}/health")
        self.assertEqual((res.status_code, res.json()), (200, {"status": "ok"}))
