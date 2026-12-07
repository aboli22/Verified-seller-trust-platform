from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase

from apps.audit import services as audit
from apps.audit.models import AuditLog


class AuditVerifyCommandTests(TestCase):
    def test_ok_then_detects_tampering(self):
        audit.record("test.one")
        audit.record("test.two")
        out = StringIO()
        call_command("audit_verify", stdout=out)
        self.assertIn("سالم", out.getvalue())
        first = AuditLog.objects.order_by("id").first()
        with connection.cursor() as cur:
            cur.execute("UPDATE audit_logs SET action = 'tampered' WHERE id = %s", [first.id])
        with self.assertRaises(CommandError):
            call_command("audit_verify")
