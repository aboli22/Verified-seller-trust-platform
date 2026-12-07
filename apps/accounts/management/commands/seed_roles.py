from django.core.management.base import BaseCommand

from apps.accounts.models import Role, RoleCode

NAMES = {
    RoleCode.PUBLIC_USER: "کاربر عادی",
    RoleCode.OWNER: "مالک کسب‌وکار",
    RoleCode.ID_REVIEWER: "کارشناس احراز هویت",
    RoleCode.CASE_REVIEWER: "کارشناس رسیدگی به شکایت",
    RoleCode.ADMIN: "مدیر سامانه",
    RoleCode.AUDITOR: "ناظر و ممیز",
}


class Command(BaseCommand):
    help = "نقش‌های استاندارد را می‌سازد (idempotent)."

    def handle(self, *args, **options):
        for code in RoleCode.ALL:
            Role.objects.get_or_create(code=code, defaults={"name": NAMES[code]})
        self.stdout.write(self.style.SUCCESS("نقش‌ها آماده است."))
