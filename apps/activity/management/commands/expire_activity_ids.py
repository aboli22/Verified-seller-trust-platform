from django.core.management.base import BaseCommand

from apps.activity.services import expire_due


class Command(BaseCommand):
    help = "شناسه‌های فعالیت با مهلت گذشته را EXPIRED می‌کند (با cron روزانه اجرا شود)."

    def handle(self, *args, **options):
        self.stdout.write(f"{expire_due()} شناسه منقضی شد.")
