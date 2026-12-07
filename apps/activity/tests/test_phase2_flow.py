import json
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import RoleCode, User
from apps.activity.models import ActivityID
from apps.audit.services import verify_chain
from apps.channels.models import DigitalAccount, OwnershipDispute
from apps.channels.services import expire_due_accounts
from apps.identity.tests.helpers import BASE, staff_client
from apps.workflow.models import StatusHistory

from .helpers import verified_owner, verify_website

SMS = "apps.accounts.tests.test_otp_flow.CaptureSms"
A, B = "09121111111", "09122222222"


def issue(c, biz_id):
    res = c.post(f"{BASE}/businesses/{biz_id}/activity-id")
    assert res.status_code == 201, res.content
    return res.json()["identifier"]


@override_settings(SMS_BACKEND=SMS)
class BusinessTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_unverified_person_cannot_create_business(self):
        from apps.identity.tests.helpers import public_client
        c = public_client(A)
        res = c.post(f"{BASE}/businesses", {"name": "x" * 3, "business_type": "SHOP"}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "PERSON_NOT_VERIFIED")

    def test_owner_role_and_isolation_between_users(self):
        c, user, biz = verified_owner(A)
        self.assertIn(RoleCode.OWNER, User.objects.get(pk=user.pk).role_codes())
        other, _, _ = verified_owner(B, name="فروشگاه ب")
        self.assertEqual(other.get(f"{BASE}/businesses/{biz}").status_code, 404)
        self.assertEqual(other.get(f"{BASE}/businesses/{biz}/digital-accounts").status_code, 404)
        self.assertEqual(other.post(f"{BASE}/businesses/{biz}/activity-id").status_code, 404)
        self.assertEqual([b["id"] for b in c.get(f"{BASE}/businesses").json()], [biz])


@override_settings(SMS_BACKEND=SMS)
class ChannelTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_add_validation_and_duplicates(self):
        c, _, biz = verified_owner(A)
        url = f"{BASE}/businesses/{biz}/digital-accounts"
        bad = c.post(url, {"platform": "INSTAGRAM", "handle": "https://evil.example/shop"}, format="json")
        self.assertEqual(bad.json()["error"]["code"], "INVALID_HANDLE")
        ok = c.post(url, {"platform": "INSTAGRAM", "handle": "@Shop.One"}, format="json")
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(ok.json()["handle"], "shop.one")
        self.assertEqual(ok.json()["ownership_status"], "UNVERIFIED")  # ثبت ساده ≠ تأیید
        self.assertEqual(c.post(url, {"platform": "INSTAGRAM", "handle": "shop.one"}, format="json").status_code, 409)

    def test_wrong_method_for_platform(self):
        c, _, biz = verified_owner(A)
        acc = c.post(f"{BASE}/businesses/{biz}/digital-accounts", {"platform": "INSTAGRAM", "handle": "shop.one"}, format="json").json()["id"]
        res = c.post(f"{BASE}/digital-accounts/{acc}/verification", {"method": "DNS_TXT"}, format="json")
        self.assertEqual(res.json()["error"]["code"], "METHOD_NOT_SUPPORTED")

    def test_dns_flow_not_found_then_verified(self):
        c, _, biz = verified_owner(A)
        acc = c.post(f"{BASE}/businesses/{biz}/digital-accounts", {"platform": "WEBSITE", "handle": "https://www.Shop-A.ir/"}, format="json").json()
        self.assertEqual(acc["handle"], "shop-a.ir")
        ch = c.post(f"{BASE}/digital-accounts/{acc['id']}/verification", {"method": "DNS_TXT"}, format="json").json()
        self.assertEqual(ch["instructions"]["record_name"], "_dcitp-verify.shop-a.ir")
        with mock.patch("apps.channels.dnscheck.lookup_txt", return_value=["something-else"]):
            self.assertEqual(c.post(f"{BASE}/digital-accounts/{acc['id']}/verification/check").json()["result"], "NOT_FOUND")
        self.assertEqual(DigitalAccount.objects.get().ownership_status, "UNVERIFIED")
        with mock.patch("apps.channels.dnscheck.lookup_txt", return_value=[ch["instructions"]["record_value"]]):
            self.assertEqual(c.post(f"{BASE}/digital-accounts/{acc['id']}/verification/check").json()["result"], "VERIFIED")
        row = DigitalAccount.objects.get()
        self.assertEqual(row.ownership_status, "VERIFIED")
        self.assertGreater(row.expires_at, timezone.now() + timedelta(days=100))
        self.assertTrue(StatusHistory.objects.filter(entity_type="digital_account", to_status="VERIFIED").exists())

    def test_bio_code_requires_reviewer_confirmation(self):
        c, _, biz = verified_owner(A)
        acc = c.post(f"{BASE}/businesses/{biz}/digital-accounts", {"platform": "TELEGRAM", "handle": "my_shop1"}, format="json").json()["id"]
        ch = c.post(f"{BASE}/digital-accounts/{acc}/verification", {"method": "BIO_CODE"}, format="json").json()
        self.assertTrue(ch["instructions"]["code"].startswith("DCITP-"))
        self.assertEqual(c.post(f"{BASE}/digital-accounts/{acc}/verification/check").json()["result"], "PENDING_REVIEW")
        self.assertEqual(DigitalAccount.objects.get().ownership_status, "PENDING_REVIEW")  # هنوز تأیید نشده

        self.assertEqual(c.get(f"{BASE}/staff/channel-checks").status_code, 403)
        r, _, _ = staff_client()
        queue = r.get(f"{BASE}/staff/channel-checks").json()
        self.assertEqual(queue[0]["expected_code"], ch["instructions"]["code"])
        short = r.post(f"{BASE}/staff/channel-checks/{queue[0]['id']}/decision", {"decision": "CONFIRM", "reason": "ok"}, format="json")
        self.assertEqual(short.json()["error"]["code"], "REASON_REQUIRED")
        res = r.post(f"{BASE}/staff/channel-checks/{queue[0]['id']}/decision",
                     {"decision": "CONFIRM", "reason": "کد در بیو صفحه مشاهده شد."}, format="json")
        self.assertEqual(res.json()["outcome"], "VERIFIED")
        self.assertEqual(DigitalAccount.objects.get().ownership_status, "VERIFIED")
        self.assertEqual(r.post(f"{BASE}/staff/channel-checks/{queue[0]['id']}/decision",
                                {"decision": "CONFIRM", "reason": "تأیید دوباره نباید ممکن باشد"}, format="json").status_code, 409)

    def test_bio_reject_marks_failed_with_note_for_owner(self):
        c, _, biz = verified_owner(A)
        acc = c.post(f"{BASE}/businesses/{biz}/digital-accounts", {"platform": "TELEGRAM", "handle": "my_shop1"}, format="json").json()["id"]
        c.post(f"{BASE}/digital-accounts/{acc}/verification", {"method": "BIO_CODE"}, format="json")
        c.post(f"{BASE}/digital-accounts/{acc}/verification/check")
        r, _, _ = staff_client()
        cid = r.get(f"{BASE}/staff/channel-checks").json()[0]["id"]
        r.post(f"{BASE}/staff/channel-checks/{cid}/decision", {"decision": "REJECT", "reason": "کد در بیو دیده نشد."}, format="json")
        listed = c.get(f"{BASE}/businesses/{biz}/digital-accounts").json()[0]
        self.assertEqual(listed["ownership_status"], "FAILED")
        self.assertIn("دیده نشد", listed["last_challenge"]["note"])
        # شروع مجدد پس از شکست مجاز است
        self.assertEqual(c.post(f"{BASE}/digital-accounts/{acc}/verification", {"method": "BIO_CODE"}, format="json").status_code, 201)

    def test_dispute_claimant_cannot_take_over_without_review(self):
        a, _, biz_a = verified_owner(A)
        verify_website(a, biz_a, "shop-a.ir")
        b, _, biz_b = verified_owner(B, name="فروشگاه ب")
        res = b.post(f"{BASE}/businesses/{biz_b}/digital-accounts", {"platform": "WEBSITE", "handle": "shop-a.ir"}, format="json")
        self.assertEqual(res.json()["ownership_status"], "DISPUTED")
        self.assertEqual(OwnershipDispute.objects.count(), 1)
        # ادعا، تأیید دارنده قبلی را برنمی‌دارد
        self.assertEqual(DigitalAccount.objects.get(business_id=biz_a).ownership_status, "VERIFIED")
        # حتی با اثبات DNS، تأیید فوری نمی‌شود
        ch = b.post(f"{BASE}/digital-accounts/{res.json()['id']}/verification", {"method": "DNS_TXT"}, format="json").json()
        with mock.patch("apps.channels.dnscheck.lookup_txt", return_value=[ch["instructions"]["record_value"]]):
            out = b.post(f"{BASE}/digital-accounts/{res.json()['id']}/verification/check").json()
        self.assertEqual(out["result"], "DISPUTE_PENDING")
        self.assertEqual(DigitalAccount.objects.get(business_id=biz_a).ownership_status, "VERIFIED")
        self.assertEqual(DigitalAccount.objects.get(business_id=biz_b).ownership_status, "DISPUTED")
        self.assertTrue(OwnershipDispute.objects.get().claimant_proof_passed)

    def test_dispute_claimant_wins_after_review(self):
        a, _, biz_a = verified_owner(A)
        verify_website(a, biz_a, "shop-a.ir")
        b, _, biz_b = verified_owner(B, name="فروشگاه ب")
        acc_b, out = verify_website(b, biz_b, "shop-a.ir")
        self.assertEqual(out["result"], "DISPUTE_PENDING")
        r, _, _ = staff_client()
        did = r.get(f"{BASE}/staff/disputes").json()[0]["id"]
        self.assertEqual(a.get(f"{BASE}/staff/disputes").status_code, 403)
        res = r.post(f"{BASE}/staff/disputes/{did}/decision", {"decision": "CLAIMANT_WINS", "reason": "مدعی کنترل دامنه را اثبات کرد."}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(DigitalAccount.objects.get(business_id=biz_a).ownership_status, "REVOKED")
        self.assertEqual(DigitalAccount.objects.get(business_id=biz_b).ownership_status, "VERIFIED")
        self.assertEqual(r.post(f"{BASE}/staff/disputes/{did}/decision", {"decision": "EXISTING_WINS", "reason": "تصمیم دوباره ممنوع است."}, format="json").status_code, 409)

    def test_dispute_existing_wins_and_proof_required(self):
        a, _, biz_a = verified_owner(A)
        verify_website(a, biz_a, "shop-a.ir")
        b, _, biz_b = verified_owner(B, name="فروشگاه ب")
        b.post(f"{BASE}/businesses/{biz_b}/digital-accounts", {"platform": "WEBSITE", "handle": "shop-a.ir"}, format="json")
        r, _, _ = staff_client()
        did = r.get(f"{BASE}/staff/disputes").json()[0]["id"]
        no_proof = r.post(f"{BASE}/staff/disputes/{did}/decision", {"decision": "CLAIMANT_WINS", "reason": "بدون اثبات نباید ممکن باشد."}, format="json")
        self.assertEqual(no_proof.json()["error"]["code"], "PROOF_REQUIRED")
        ok = r.post(f"{BASE}/staff/disputes/{did}/decision", {"decision": "EXISTING_WINS", "reason": "دارنده قبلی مالک معتبر است."}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(DigitalAccount.objects.get(business_id=biz_a).ownership_status, "VERIFIED")
        self.assertEqual(DigitalAccount.objects.get(business_id=biz_b).ownership_status, "FAILED")

    def test_dispute_party_views_and_privacy(self):
        a, _, biz_a = verified_owner(A)
        verify_website(a, biz_a, "shop-a.ir")
        b, _, biz_b = verified_owner(B, name="فروشگاه ب")
        b.post(f"{BASE}/businesses/{biz_b}/digital-accounts", {"platform": "WEBSITE", "handle": "shop-a.ir"}, format="json")
        listed = a.get(f"{BASE}/disputes").json()
        self.assertEqual(listed[0]["my_role"], "EXISTING")
        self.assertNotIn("فروشگاه ب", json.dumps(listed, ensure_ascii=False))  # هویت طرف مقابل فاش نمی‌شود
        did = listed[0]["id"]
        self.assertEqual(b.post(f"{BASE}/disputes/{did}/response", {"text": "من مالک واقعی هستم و پاسخ می‌دهم"}, format="json").status_code, 403)
        self.assertEqual(a.post(f"{BASE}/disputes/{did}/response", {"text": "این دامنه متعلق به ماست، مدرک دارم."}, format="json").status_code, 200)
        outsider, _, _ = verified_owner("09123333333", name="ثالث")
        self.assertEqual(outsider.get(f"{BASE}/disputes/{did}").status_code, 404)

    def test_stale_verification_does_not_block_new_claimant(self):
        a, _, biz_a = verified_owner(A)
        verify_website(a, biz_a, "shop-a.ir")
        DigitalAccount.objects.update(expires_at=timezone.now() - timedelta(days=1))
        b, _, biz_b = verified_owner(B, name="فروشگاه ب")
        res = b.post(f"{BASE}/businesses/{biz_b}/digital-accounts", {"platform": "WEBSITE", "handle": "shop-a.ir"}, format="json")
        self.assertEqual(res.json()["ownership_status"], "UNVERIFIED")
        self.assertEqual(DigitalAccount.objects.get(business_id=biz_a).ownership_status, "EXPIRED")

    def test_expire_job_and_remove(self):
        a, _, biz = verified_owner(A)
        acc, _ = verify_website(a, biz, "shop-a.ir")
        DigitalAccount.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(expire_due_accounts(), 1)
        self.assertEqual(DigitalAccount.objects.get().ownership_status, "EXPIRED")
        self.assertEqual(a.post(f"{BASE}/digital-accounts/{acc}/remove", {"reason": "دیگر استفاده نمی‌شود"}, format="json").status_code, 200)
        self.assertEqual(DigitalAccount.objects.get().ownership_status, "REVOKED")


@override_settings(SMS_BACKEND=SMS)
class ActivityIdTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_not_eligible_without_verified_account(self):
        c, _, biz = verified_owner(A)
        status = c.get(f"{BASE}/businesses/{biz}/activity-id").json()
        self.assertEqual(status, {"issued": False, "eligible": False, "missing": ["NO_VERIFIED_ACCOUNT"]})
        res = c.post(f"{BASE}/businesses/{biz}/activity-id")
        self.assertEqual(res.json()["error"]["code"], "NOT_ELIGIBLE")
        self.assertFalse(ActivityID.objects.exists())

    def test_issue_and_public_lookup_exposes_only_allowed_fields(self):
        c, user, biz = verified_owner(A, public_phone="02112345678")
        verify_website(c, biz, "shop-a.ir")
        ident = issue(c, biz)
        self.assertEqual(c.post(f"{BASE}/businesses/{biz}/activity-id").status_code, 409)  # شناسه تغییر/تکرار نمی‌شود

        anon = APIClient()
        res = anon.get(f"{BASE}/activity-ids/{ident.lower()}")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ACTIVE")
        self.assertFalse(body["transaction_guarantee"])
        self.assertEqual(body["verified_accounts"][0]["handle"], "shop-a.ir")
        self.assertEqual(body["verification_scope"], ["identity", "account_ownership"])
        self.assertEqual(body["trust_level"], 3)
        self.assertIn("address", body["contact"])      # نشانی فروشگاه به‌طور پیش‌فرض
        self.assertNotIn("phone", body["contact"])     # شماره فقط با رضایت صریح
        raw = res.content.decode()
        for secret in [str(user.id), user.phone, "09121111111", "owner_person", "national", "legal_name"]:
            self.assertNotIn(secret, raw)
        self.assertEqual(res["Cache-Control"], "public, max-age=30")

        # رضایت صریح -> نمایش شماره؛ پس‌گرفتن -> محو فوری
        self.assertEqual(c.put(f"{BASE}/businesses/{biz}/disclosure", {"field": "PHONE", "consent": True}, format="json").status_code, 200)
        self.assertEqual(anon.get(f"{BASE}/activity-ids/{ident}").json()["contact"]["phone"], "02112345678")
        c.put(f"{BASE}/businesses/{biz}/disclosure", {"field": "PHONE", "consent": False}, format="json")
        self.assertNotIn("phone", anon.get(f"{BASE}/activity-ids/{ident}").json()["contact"])

    def test_blogger_address_hidden_without_consent(self):
        c, _, biz = verified_owner(A, name="بلاگر الف", btype="BLOGGER", address="تهران، منزل شخصی")
        verify_website(c, biz, "blog-a.ir")
        ident = issue(c, biz)
        self.assertEqual(APIClient().get(f"{BASE}/activity-ids/{ident}").json()["contact"], {})
        c.put(f"{BASE}/businesses/{biz}/disclosure", {"field": "ADDRESS", "consent": True}, format="json")
        self.assertIn("address", APIClient().get(f"{BASE}/activity-ids/{ident}").json()["contact"])

    def test_invalid_or_unknown_identifiers_return_same_404(self):
        c, _, biz = verified_owner(A)
        verify_website(c, biz, "shop-a.ir")
        ident = issue(c, biz)
        broken = ident[:-1] + ("0" if ident[-1] != "0" else "1")  # نویسه کنترلی غلط
        from apps.activity.identifiers import generate_identifier
        for value in [broken, generate_identifier(), "garbage", "ACT-"]:
            res = APIClient().get(f"{BASE}/activity-ids/{value}")
            self.assertEqual(res.status_code, 404, value)
            self.assertEqual(res.json()["error"]["code"], "NOT_FOUND")

    def test_qr_and_account_link(self):
        c, _, biz = verified_owner(A)
        acc, _ = verify_website(c, biz, "shop-a.ir")
        ident = issue(c, biz)
        qr = APIClient().get(f"{BASE}/activity-ids/{ident}/qr")
        self.assertEqual(qr.status_code, 200)
        self.assertEqual(qr["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", qr.content)
        token = DigitalAccount.objects.get(pk=acc).public_token
        link = APIClient().get(f"{BASE}/account-links/{token}")
        self.assertEqual(link.status_code, 200)
        self.assertTrue(link.json()["valid_for_this_account_only"])
        self.assertEqual(link.json()["handle"], "shop-a.ir")
        self.assertEqual(APIClient().get(f"{BASE}/account-links/not-a-real-token").status_code, 404)
        c.post(f"{BASE}/digital-accounts/{acc}/remove", {"reason": "حذف آزمایشی"}, format="json")
        self.assertEqual(APIClient().get(f"{BASE}/account-links/{token}").status_code, 404)
        self.assertEqual(APIClient().get(f"{BASE}/activity-ids/{ident}").json()["verified_accounts"], [])

    def test_disputed_account_is_never_public(self):
        a, _, biz_a = verified_owner(A)
        verify_website(a, biz_a, "shop-a.ir")
        b, _, biz_b = verified_owner(B, name="فروشگاه ب")
        acc_b = b.post(f"{BASE}/businesses/{biz_b}/digital-accounts", {"platform": "WEBSITE", "handle": "shop-a.ir"}, format="json").json()
        token = DigitalAccount.objects.get(pk=acc_b["id"]).public_token
        self.assertEqual(APIClient().get(f"{BASE}/account-links/{token}").status_code, 404)

    def test_staff_status_changes_require_reason_scope_and_follow_rules(self):
        c, _, biz = verified_owner(A)
        verify_website(c, biz, "shop-a.ir")
        ident = issue(c, biz)
        anon = APIClient()
        case, _, _ = staff_client("case@example.com", "09120000009", RoleCode.CASE_REVIEWER)
        idr, _, _ = staff_client("idr@example.com", "09120000008", RoleCode.ID_REVIEWER)
        url = f"{BASE}/staff/activity-ids/{ident}/status"
        self.assertEqual(c.post(url, {"to_status": "SUSPENDED", "reason": "x" * 20, "scope": "همه"}, format="json").status_code, 403)
        self.assertEqual(idr.post(url, {"to_status": "SUSPENDED", "reason": "x" * 20, "scope": "همه"}, format="json").status_code, 403)
        self.assertEqual(case.post(url, {"to_status": "SUSPENDED", "reason": "کم"}, format="json").json()["error"]["code"], "REASON_REQUIRED")
        no_scope = case.post(url, {"to_status": "SUSPENDED", "reason": "بررسی شکایت‌های متعدد در جریان است."}, format="json")
        self.assertEqual(no_scope.json()["error"]["code"], "SCOPE_REQUIRED")
        ok = case.post(url, {"to_status": "SUSPENDED", "reason": "بررسی شکایت‌های متعدد در جریان است.", "scope": "نمایش عمومی"}, format="json")
        self.assertEqual(ok.status_code, 200, ok.content)
        pub = anon.get(f"{BASE}/activity-ids/{ident}").json()
        self.assertEqual(pub["status"], "SUSPENDED")
        self.assertEqual(pub["verified_accounts"], [])
        self.assertEqual(case.post(url, {"to_status": "REVOKED", "reason": "تخلف در رسیدگی تأیید شد."}, format="json").status_code, 200)
        again = case.post(url, {"to_status": "ACTIVE", "reason": "لغو را نباید بتوان برگرداند."}, format="json")
        self.assertEqual(again.json()["error"]["code"], "INVALID_TRANSITION")
        self.assertEqual(anon.get(f"{BASE}/activity-ids/{ident}").json()["status"], "REVOKED")
        self.assertEqual(c.post(f"{BASE}/businesses/{biz}/activity-id/renew").status_code, 409)  # لغوشده تمدید نمی‌شود
        self.assertEqual(StatusHistory.objects.filter(entity_type="activity_id").count(), 3)
        detail = case.get(f"{BASE}/staff/activity-ids/{ident}").json()
        self.assertEqual(detail["stored_status"], "REVOKED")
        self.assertEqual(len(detail["history"]), 3)

    def test_expiry_and_renewal(self):
        c, _, biz = verified_owner(A)
        verify_website(c, biz, "shop-a.ir")
        ident = issue(c, biz)
        ActivityID.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        # قبل از اجرای job، خواندن عمومی هم منقضی نشان می‌دهد
        self.assertEqual(APIClient().get(f"{BASE}/activity-ids/{ident}").json()["status"], "EXPIRED")
        from apps.activity.services import expire_due
        self.assertEqual(expire_due(), 1)
        self.assertEqual(ActivityID.objects.get().status, "EXPIRED")
        DigitalAccount.objects.update(expires_at=timezone.now() + timedelta(days=30))
        res = c.post(f"{BASE}/businesses/{biz}/activity-id/renew")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["identifier"], ident)  # شناسه همان است
        self.assertEqual(APIClient().get(f"{BASE}/activity-ids/{ident}").json()["status"], "ACTIVE")

    def test_renew_requires_eligibility(self):
        c, _, biz = verified_owner(A)
        acc, _ = verify_website(c, biz, "shop-a.ir")
        issue(c, biz)
        c.post(f"{BASE}/digital-accounts/{acc}/remove", {"reason": "حذف"}, format="json")
        res = c.post(f"{BASE}/businesses/{biz}/activity-id/renew")
        self.assertEqual(res.json()["error"]["code"], "NOT_ELIGIBLE")

    def test_business_name_locked_after_issuance_and_audit_chain_valid(self):
        c, _, biz = verified_owner(A)
        verify_website(c, biz, "shop-a.ir")
        issue(c, biz)
        locked = c.patch(f"{BASE}/businesses/{biz}", {"name": "نام تازه"}, format="json")
        self.assertEqual(locked.json()["error"]["code"], "CHANGE_REQUIRES_REVIEW")
        self.assertEqual(c.patch(f"{BASE}/businesses/{biz}", {"description": "توضیح تازه"}, format="json").status_code, 200)
        ok, bad = verify_chain()
        self.assertTrue(ok, bad)

    @override_settings(ACTIVITY_ID_REQUIRES_VERIFIED_ACCOUNT=False)
    def test_policy_switch_allows_issue_without_account(self):
        c, _, biz = verified_owner(A)
        ident = issue(c, biz)
        body = APIClient().get(f"{BASE}/activity-ids/{ident}").json()
        self.assertEqual(body["verified_accounts"], [])
        self.assertEqual(body["trust_level"], 2)
