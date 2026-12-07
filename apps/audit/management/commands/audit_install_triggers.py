from django.core.management.base import BaseCommand
from django.db import connection

SQL = """
CREATE OR REPLACE FUNCTION audit_logs_block_mutation() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS audit_logs_no_mutation ON audit_logs;
CREATE TRIGGER audit_logs_no_mutation
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION audit_logs_block_mutation();
"""


class Command(BaseCommand):
    help = "تریگر ضد-ویرایش و ضد-حذف را روی audit_logs نصب می‌کند (idempotent). بعد از هر migrate اجرا شود."

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            cursor.execute(SQL)
        self.stdout.write(self.style.SUCCESS("تریگر audit_logs نصب شد."))
