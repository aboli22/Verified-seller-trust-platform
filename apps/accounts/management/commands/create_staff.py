import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts import totp
from apps.accounts.models import MFADevice, Role, RoleCode, User, UserRole
from apps.accounts.services_otp import normalize_phone
from apps.core import crypto


class Command(BaseCommand):
    help = "کاربر کارمندی با رمز و TOTP می‌سازد. رمز از ورودی تعاملی گرفته می‌شود (نه آرگومان خط فرمان)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--phone", required=True)
        parser.add_argument("--role", required=True, choices=sorted(RoleCode.STAFF))

    def handle(self, *args, **o):
        email = o["email"].strip().lower()
        try:
            phone = normalize_phone(o["phone"])
        except ValueError:
            raise CommandError("شماره موبایل نامعتبر است.")
        if User.objects.filter(email=email).exists() or User.objects.filter(phone=phone).exists():
            raise CommandError("کاربری با این ایمیل یا شماره وجود دارد.")
        password = getpass.getpass("رمز عبور: ")
        if password != getpass.getpass("تکرار رمز: "):
            raise CommandError("رمزها یکسان نیست.")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages))

        secret = totp.generate_secret()
        self.stdout.write("این آدرس را در برنامه Authenticator اضافه کنید (فقط همین یک بار نمایش داده می‌شود):")
        self.stdout.write(totp.provisioning_uri(secret, email))
        code = input("کد ۶ رقمی فعلی برای تأیید: ").strip()
        if totp.verify(secret, code) is None:
            raise CommandError("کد TOTP درست نبود؛ هیچ کاربری ساخته نشد.")

        with transaction.atomic():
            user = User.objects.create_user(phone=phone, email=email, phone_verified_at=timezone.now(), mfa_enabled=True)
            user.set_password(password)
            user.save(update_fields=["password"])
            role, _ = Role.objects.get_or_create(code=o["role"], defaults={"name": o["role"]})
            UserRole.objects.create(user=user, role=role)
            MFADevice.objects.create(user=user, secret_enc=crypto.encrypt_text(secret, f"mfa:{user.id}"), confirmed_at=timezone.now())
        self.stdout.write(self.style.SUCCESS(f"کاربر کارمندی {email} ساخته شد."))
