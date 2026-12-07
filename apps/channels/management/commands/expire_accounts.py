from django.core.management.base import BaseCommand

from apps.channels.services import expire_due_accounts


class Command(BaseCommand):
    help = "حساب‌های دیجیتال با تأیید منقضی‌شده را EXPIRED می‌کند (با cron روزانه اجرا شود)."

    def handle(self, *args, **options):
        self.stdout.write(f"{expire_due_accounts()} حساب منقضی شد.")
