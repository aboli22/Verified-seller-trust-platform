import re

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

APPEND_ONLY = ("audit_logs", "status_history", "case_actions")


class Command(BaseCommand):
    help = ("به نقش پایگاه داده زمان اجرا (بدون DDL) فقط دسترسی لازم را می‌دهد و UPDATE/DELETE را روی جدول‌های فقط‌درج می‌گیرد. "
            "با کاربر مالک (دارای دسترسی DDL) و پس از هر migrate اجرا شود؛ idempotent است.")

    def add_arguments(self, parser):
        parser.add_argument("--role", required=True)

    def handle(self, *args, **options):
        role = options["role"]
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
            raise CommandError("نام نقش نامعتبر است.")
        statements = [
            f'GRANT USAGE ON SCHEMA public TO "{role}"',
            f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{role}"',
            f'REVOKE UPDATE, DELETE, TRUNCATE ON {", ".join(APPEND_ONLY)} FROM "{role}"',
            f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "{role}"',
        ]
        with connection.cursor() as cursor:
            for sql in statements:
                cursor.execute(sql)
        self.stdout.write(self.style.SUCCESS(f"دسترسی‌های نقش {role} تنظیم شد."))
