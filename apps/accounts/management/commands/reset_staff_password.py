import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Session, User
from apps.audit import services as audit


class Command(BaseCommand):
    help = "رمز عبور کارمند را عوض می‌کند، قفل را برمی‌دارد و همه نشست‌ها را باطل می‌کند. رمز تعاملی گرفته می‌شود (نه آرگومان)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)

    def handle(self, *args, **o):
        user = User.objects.filter(email=o["email"].strip().lower()).first()
        if user is None or not user.is_staff_user():
            raise CommandError("کارمندی با این ایمیل پیدا نشد.")
        password = getpass.getpass("رمز جدید: ")
        if password != getpass.getpass("تکرار رمز: "):
            raise CommandError("رمزها یکسان نیست.")
        try:
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages))
        with transaction.atomic():
            user.set_password(password)
            user.failed_login_count, user.locked_until = 0, None
            user.save(update_fields=["password", "failed_login_count", "locked_until", "updated_at"])
            Session.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())
            audit.record("user.password_reset", entity_type="user", entity_id=user.id, metadata={"via": "cli"})
        self.stdout.write(self.style.SUCCESS("رمز عبور عوض شد و نشست‌های قبلی باطل شدند."))
