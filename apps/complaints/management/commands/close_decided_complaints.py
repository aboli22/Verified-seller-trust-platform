from django.core.management.base import BaseCommand

from apps.complaints.services import close_decided


class Command(BaseCommand):
    help = "پرونده‌های تصمیم‌گرفته‌شده را پس از پایان مهلت اعتراض می‌بندد (cron روزانه)."

    def handle(self, *args, **options):
        self.stdout.write(f"{close_decided()} پرونده بسته شد.")
