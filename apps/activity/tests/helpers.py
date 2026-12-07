from unittest import mock

from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services_otp import normalize_phone
from apps.identity.models import Person
from apps.identity.tests.helpers import BASE, public_client


def verified_owner(phone, *, name="فروشگاه الف", btype="SHOP", address="تهران، خیابان نمونه، پلاک ۱", public_phone=""):
    """کاربر با ورود واقعی OTP، هویت تأییدشده (مستقیم در DB) و یک کسب‌وکار. خروجی: (client, user, business_id)."""
    c = public_client(phone)
    user = User.objects.get(phone=normalize_phone(phone))
    Person.objects.create(user=user, person_type="NATURAL", display_name=name, verification_status="VERIFIED", verified_at=timezone.now())
    res = c.post(f"{BASE}/businesses", {"name": name, "business_type": btype, "public_address": address, "public_phone": public_phone}, format="json")
    assert res.status_code == 201, res.content
    return c, user, res.json()["id"]


def verify_website(c, business_id, domain):
    """ثبت وب‌سایت و تأیید از مسیر DNS (جست‌وجوی DNS شبیه‌سازی می‌شود). خروجی: (account_id, نتیجه check)."""
    acc = c.post(f"{BASE}/businesses/{business_id}/digital-accounts", {"platform": "WEBSITE", "handle": domain}, format="json")
    assert acc.status_code == 201, acc.content
    acc_id = acc.json()["id"]
    ch = c.post(f"{BASE}/digital-accounts/{acc_id}/verification", {"method": "DNS_TXT"}, format="json")
    assert ch.status_code == 201, ch.content
    token = ch.json()["instructions"]["record_value"]
    with mock.patch("apps.channels.dnscheck.lookup_txt", return_value=[token]):
        res = c.post(f"{BASE}/digital-accounts/{acc_id}/verification/check")
    assert res.status_code == 200, res.content
    return acc_id, res.json()
