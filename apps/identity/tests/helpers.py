import re

from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts import totp
from apps.accounts.models import MFADevice, Role, RoleCode, User, UserRole
from apps.accounts.tests.test_otp_flow import CaptureSms
from apps.core import crypto

BASE = "/api/v1"
PASSWORD = "Correct-Horse-Battery-9"
PNG = b"\x89PNG\r\n\x1a\n" + b"fake-png-body" * 10
JPG = b"\xff\xd8\xff\xe0" + b"fake-jpg-body" * 10
PDF = b"%PDF-1.4\n" + b"fake-pdf-body" * 10

NID_A = "0499370899"
NID_B = "1234567891"


def public_client(phone):
    """ورود کاربر عادی از مسیر واقعی OTP."""
    cache.clear()
    c = APIClient()
    assert c.post(f"{BASE}/auth/otp/request", {"phone": phone}, format="json").status_code == 202
    code = re.search(r"\d{6}", CaptureSms.sent[-1][1]).group(0)
    res = c.post(f"{BASE}/auth/otp/verify", {"phone": phone, "code": code}, format="json")
    assert res.status_code == 200, res.content
    c.credentials(HTTP_AUTHORIZATION="Bearer " + res.json()["access_token"])
    return c


def staff_client(email="reviewer@example.com", phone="09120000001", role=RoleCode.ID_REVIEWER):
    """کاربر کارمندی با رمز + TOTP و ورود از مسیر واقعی دومرحله‌ای."""
    from apps.accounts.services_otp import normalize_phone
    secret = totp.generate_secret()
    user = User.objects.create_user(phone=normalize_phone(phone), email=email)
    user.set_password(PASSWORD)
    user.save(update_fields=["password"])
    r, _ = Role.objects.get_or_create(code=role, defaults={"name": role})
    UserRole.objects.create(user=user, role=r)
    from django.utils import timezone
    MFADevice.objects.create(user=user, secret_enc=crypto.encrypt_text(secret, f"mfa:{user.id}"), confirmed_at=timezone.now())
    cache.clear()
    c = APIClient()
    res = c.post(f"{BASE}/auth/staff/login", {"email": email, "password": PASSWORD}, format="json")
    assert res.status_code == 200, res.content
    res = c.post(f"{BASE}/auth/staff/mfa", {"mfa_token": res.json()["mfa_token"], "code": totp.code_for(secret)}, format="json")
    assert res.status_code == 200, res.content
    c.credentials(HTTP_AUTHORIZATION="Bearer " + res.json()["access_token"])
    return c, user, secret


def upload(c, kind, content, name="f.bin"):
    from django.core.files.uploadedfile import SimpleUploadedFile
    return c.post(f"{BASE}/documents", {"kind": kind, "file": SimpleUploadedFile(name, content)}, format="multipart")


def submit_full_request(c, nid=NID_A):
    """پروفایل + هویت + مدارک + کد چهره + ثبت درخواست. خروجی: (request_id, [doc_ids], liveness_code)."""
    assert c.put(f"{BASE}/persons/me", {"person_type": "NATURAL", "display_name": "فروشگاه نمونه"}, format="json").status_code == 200
    r = c.put(f"{BASE}/persons/me/identity", {"legal_name": "علی نمونه", "national_id": nid, "address": "تهران"}, format="json")
    assert r.status_code == 200, r.content
    d1 = upload(c, "ID_CARD", PNG).json()["id"]
    d2 = upload(c, "FACE_MEDIA", JPG).json()["id"]
    ch = c.post(f"{BASE}/verifications/liveness-challenge").json()
    res = c.post(f"{BASE}/verifications", {"document_ids": [d1, d2], "liveness_id": ch["id"]}, format="json")
    assert res.status_code == 201, res.content
    return res.json()["id"], [d1, d2], ch["code"]
