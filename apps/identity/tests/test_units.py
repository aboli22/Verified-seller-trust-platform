from cryptography.exceptions import InvalidTag
from django.test import SimpleTestCase, override_settings

from apps.accounts import totp
from apps.core import crypto
from apps.identity.validators import normalize_national_id, sniff_mime

KEY = "v1:" + "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVowMTIzNDU="  # 32 بایت، فقط برای تست


class NationalIdTests(SimpleTestCase):
    def test_valid(self):
        self.assertEqual(normalize_national_id("0499370899"), "0499370899")
        self.assertEqual(normalize_national_id("۱۲۳۴۵۶۷۸۹۱"), "1234567891")

    def test_invalid(self):
        for bad in ["1111111111", "0499370898", "abc", "123", "", "04993708991"]:
            with self.assertRaises(ValueError, msg=bad):
                normalize_national_id(bad)


class MimeTests(SimpleTestCase):
    def test_sniff(self):
        self.assertEqual(sniff_mime(b"%PDF-1.7"), "application/pdf")
        self.assertEqual(sniff_mime(b"\xff\xd8\xff\xe0"), "image/jpeg")
        self.assertIsNone(sniff_mime(b"MZ\x90\x00 executable"))
        self.assertIsNone(sniff_mime(b"<html><script>"))


@override_settings(FIELD_ENCRYPTION_KEYS=KEY)
class CryptoTests(SimpleTestCase):
    def test_roundtrip_and_aad_binding(self):
        token = crypto.encrypt_text("سلام", "person:1:name")
        self.assertEqual(crypto.decrypt_text(token, "person:1:name"), "سلام")
        with self.assertRaises(InvalidTag):
            crypto.decrypt_text(token, "person:2:name")  # جابه‌جایی ciphertext بین ردیف‌ها شناسایی می‌شود

    def test_key_rotation_keeps_old_data_readable(self):
        old = crypto.encrypt_text("x", "a")
        rotated = "v2:" + "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=" + "," + KEY
        with override_settings(FIELD_ENCRYPTION_KEYS=rotated):
            self.assertEqual(crypto.decrypt_text(old, "a"), "x")
            self.assertTrue(crypto.encrypt_text("y", "a"))

    def test_blind_index_is_stable_and_purpose_bound(self):
        with override_settings(NATIONAL_ID_HASH_KEY="k" * 40):
            a = crypto.blind_index("0499370899", "national_id")
            self.assertEqual(a, crypto.blind_index("0499370899", "national_id"))
            self.assertNotEqual(a, crypto.blind_index("0499370899", "other"))


class TotpTests(SimpleTestCase):
    def test_rfc6238_vector(self):
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # "12345678901234567890"
        self.assertEqual(totp._hotp(secret, 59 // 30, 6), "287082")

    def test_replay_rejected(self):
        secret = totp.generate_secret()
        step = totp.verify(secret, totp.code_for(secret, at=1_000_000), at=1_000_000)
        self.assertIsNotNone(step)
        self.assertIsNone(totp.verify(secret, totp.code_for(secret, at=1_000_000), at=1_000_000, last_used_step=step))
