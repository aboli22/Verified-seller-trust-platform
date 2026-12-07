from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts import totp
from apps.accounts.models import MFADevice, Session, User
from apps.audit import services as audit
from apps.core import crypto


class Command(BaseCommand):
    help = ("بازیابی تأیید دومرحله‌ای کارمندی که دستگاه Authenticator را گم کرده است: TOTP جدید می‌سازد و همه نشست‌ها را باطل می‌کند. "
            "فقط با دسترسی به سرور اجرا می‌شود؛ پیش از اجرا هویت کارمند را حضوری یا با روش معتبر دیگر احراز کنید.")

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)

    def handle(self, *args, **o):
        user = User.objects.filter(email=o["email"].strip().lower()).first()
        if user is None or not user.is_staff_user():
            raise CommandError("کارمندی با این ایمیل پیدا نشد.")
        secret = totp.generate_secret()
        self.stdout.write("این آدرس را در برنامه Authenticator جدید اضافه کنید (فقط همین یک بار نمایش داده می‌شود):")
        self.stdout.write(totp.provisioning_uri(secret, user.email))
        if totp.verify(secret, input("کد ۶ رقمی فعلی برای تأیید: ").strip()) is None:
            raise CommandError("کد TOTP درست نبود؛ هیچ تغییری اعمال نشد.")
        with transaction.atomic():
            MFADevice.objects.filter(user=user).delete()
            MFADevice.objects.create(user=user, secret_enc=crypto.encrypt_text(secret, f"mfa:{user.id}"), confirmed_at=timezone.now())
            Session.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())
            User.objects.filter(pk=user.pk).update(mfa_enabled=True, failed_login_count=0, locked_until=None)
            audit.record("user.mfa_reset", entity_type="user", entity_id=user.id, metadata={"via": "cli"})
        self.stdout.write(self.style.SUCCESS("تأیید دومرحله‌ای بازنشانی شد و نشست‌های قبلی باطل شدند."))
