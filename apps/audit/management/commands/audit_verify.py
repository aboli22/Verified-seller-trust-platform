from django.core.management.base import BaseCommand, CommandError

from apps.audit.services import verify_chain


class Command(BaseCommand):
    help = "سلامت زنجیره هش ممیزی را بررسی می‌کند. با خطا (کد خروج غیرصفر) تمام می‌شود؛ برای cron و آزمون بازیابی پشتیبان."

    def handle(self, *args, **options):
        ok, bad_id = verify_chain()
        if not ok:
            raise CommandError(f"زنجیره ممیزی از رکورد {bad_id} ناسازگار است.")
        self.stdout.write(self.style.SUCCESS("زنجیره ممیزی سالم است."))
