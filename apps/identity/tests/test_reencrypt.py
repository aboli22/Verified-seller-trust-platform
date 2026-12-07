import base64
import shutil
import tempfile
from io import StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import MFADevice, User
from apps.core import crypto
from apps.identity import services
from apps.identity.models import Document, Person, PersonIdentityPrivate
from apps.identity.storage import LocalPrivateStorage

from .helpers import PNG

K1 = "v1:" + base64.b64encode(b"1" * 32).decode()
K2 = "v2:" + base64.b64encode(b"2" * 32).decode()


class ReencryptTests(TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        o = override_settings(DOCUMENT_STORAGE_ROOT=self.root)
        o.enable()
        self.addCleanup(o.disable)

    def _seed(self):
        user = User.objects.create_user(phone="+989121234567", email="s@example.com")
        person = Person.objects.create(user=user, person_type="NATURAL", display_name="الف")
        PersonIdentityPrivate.objects.create(
            person=person, national_id_hash="h" * 64,
            legal_name_enc=crypto.encrypt_text("علی نمونه", services._aad(person.id, "legal_name")),
            national_id_enc=crypto.encrypt_text("0499370899", services._aad(person.id, "national_id")))
        MFADevice.objects.create(user=user, secret_enc=crypto.encrypt_text("TOTPSECRET", f"mfa:{user.id}"), confirmed_at=timezone.now())
        doc = services.upload_document(user, SimpleUploadedFile("a.png", PNG), "ID_CARD")
        return user, person, doc

    def test_dry_run_then_migrate_then_old_key_can_be_dropped(self):
        with override_settings(FIELD_ENCRYPTION_KEYS=K1):
            user, person, doc = self._seed()
        with override_settings(FIELD_ENCRYPTION_KEYS=f"{K2},{K1}"):
            out = StringIO()
            call_command("reencrypt_data", "--dry-run", stdout=out)
            self.assertIn("'identity_fields': 2", out.getvalue())
            self.assertEqual(crypto.key_id_of_text(PersonIdentityPrivate.objects.get().legal_name_enc), "v1")  # دست‌نخورده
            call_command("reencrypt_data", stdout=StringIO())
            ident = PersonIdentityPrivate.objects.get()
            self.assertEqual(crypto.key_id_of_text(ident.legal_name_enc), "v2")
            self.assertEqual(crypto.key_id_of_text(MFADevice.objects.get().secret_enc), "v2")
            self.assertEqual(crypto.key_id_of_bytes(LocalPrivateStorage().read(doc.storage_key)), "v2")
            out2 = StringIO()
            call_command("reencrypt_data", stdout=out2)
            self.assertIn("{'identity_fields': 0, 'mfa_secrets': 0, 'complaint_contacts': 0, 'documents': 0}", out2.getvalue())
        # کلید قدیمی حذف شد؛ همه داده‌ها همچنان خوانا هستند
        with override_settings(FIELD_ENCRYPTION_KEYS=K2):
            ident = PersonIdentityPrivate.objects.get()
            self.assertEqual(crypto.decrypt_text(ident.national_id_enc, services._aad(person.id, "national_id")), "0499370899")
            self.assertEqual(crypto.decrypt_text(MFADevice.objects.get().secret_enc, f"mfa:{user.id}"), "TOTPSECRET")
            self.assertEqual(services.read_document_bytes(Document.objects.get()), PNG)

    def test_unreadable_item_is_reported_and_command_fails(self):
        with override_settings(FIELD_ENCRYPTION_KEYS=K1):
            self._seed()
        with override_settings(FIELD_ENCRYPTION_KEYS=K2):  # کلید قدیمی از فهرست حذف شده: انتقال ممکن نیست
            with self.assertRaises(CommandError):
                call_command("reencrypt_data", stdout=StringIO())
