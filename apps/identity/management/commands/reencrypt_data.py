from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import MFADevice
from apps.audit import services as audit
from apps.complaints.models import Complaint
from apps.core import crypto
from apps.identity import services
from apps.identity.models import Document, PersonIdentityPrivate
from apps.identity.storage import LocalPrivateStorage

IDENTITY_FIELDS = ("legal_name", "national_id", "address", "registration_no")


class Command(BaseCommand):
    help = ("همه داده‌های رمزنگاری‌شده (هویت، رازهای TOTP، راه تماس شکایت، فایل مدارک) را با کلید فعال (اولین کلید FIELD_ENCRYPTION_KEYS) "
            "دوباره رمز می‌کند. پس از چرخش کلید اجرا کنید؛ وقتی همه موارد منتقل شدند، کلید قدیمی را می‌توان حذف کرد. --dry-run فقط می‌شمارد.")

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **o):
        dry = o["dry_run"]
        active = crypto.active_key_id()
        counts = {"identity_fields": 0, "mfa_secrets": 0, "complaint_contacts": 0, "documents": 0}
        errors = []

        def text(token, aad, label):
            """توکن را در صورت نیاز دوباره رمز می‌کند؛ توکن جدید یا None (نیازی نیست)."""
            try:
                if crypto.key_id_of_text(token) == active:
                    return None
                return token if dry else crypto.reencrypt_text(token, aad)
            except Exception:
                errors.append(label)
                return None

        for row in PersonIdentityPrivate.objects.iterator():
            changed = {}
            for f in IDENTITY_FIELDS:
                token = getattr(row, f"{f}_enc")
                if token:
                    new = text(token, services._aad(row.person_id, f), f"identity:{row.person_id}:{f}")
                    if new is not None:
                        changed[f"{f}_enc"] = new
            if changed:
                counts["identity_fields"] += len(changed)
                if not dry:
                    PersonIdentityPrivate.objects.filter(pk=row.pk).update(**changed)

        for dev in MFADevice.objects.iterator():
            new = text(dev.secret_enc, f"mfa:{dev.user_id}", f"mfa:{dev.id}")
            if new is not None:
                counts["mfa_secrets"] += 1
                if not dry:
                    MFADevice.objects.filter(pk=dev.pk).update(secret_enc=new)

        for c in Complaint.objects.exclude(reporter_contact_enc="").iterator():
            new = text(c.reporter_contact_enc, f"complaint:{c.id}:contact", f"complaint:{c.id}")
            if new is not None:
                counts["complaint_contacts"] += 1
                if not dry:
                    Complaint.objects.filter(pk=c.pk).update(reporter_contact_enc=new)

        storage = LocalPrivateStorage()
        for doc in Document.objects.filter(deleted_at__isnull=True).iterator():
            try:
                blob = storage.read(doc.storage_key)
                if crypto.key_id_of_bytes(blob) == active:
                    continue
                if not dry:
                    aad = services._doc_aad(doc.id).encode()
                    storage.save(doc.storage_key, crypto.encrypt_bytes(crypto.decrypt_bytes(blob, aad), aad))
                counts["documents"] += 1
            except Exception:
                errors.append(f"document:{doc.id}")

        self.stdout.write(f"کلید فعال: {active} | {'(آزمایشی) نیازمند انتقال' if dry else 'منتقل‌شده'}: {counts}")
        if not dry and any(counts.values()):
            audit.record("crypto.reencrypted", metadata={"active_key": active, **counts})
        if errors:
            raise CommandError(f"{len(errors)} مورد منتقل نشد (کلید قدیمی را حذف نکنید): {', '.join(errors[:10])}")
