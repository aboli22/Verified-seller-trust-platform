from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from apps.accounts import totp
from apps.accounts.models import MFADevice, RoleCode, Session, User
from apps.audit.models import AuditLog
from apps.core import crypto
from apps.identity.tests.helpers import PASSWORD


class StaffRecoveryTests(TestCase):
    def setUp(self):
        from apps.accounts.models import Role, UserRole
        self.user = User.objects.create_user(phone="+989121234567", email="rev@example.com", mfa_enabled=True)
        self.user.set_password(PASSWORD)
        self.user.save()
        UserRole.objects.create(user=self.user, role=Role.objects.get_or_create(code=RoleCode.ID_REVIEWER, defaults={"name": "x"})[0])
        self.old_secret = totp.generate_secret()
        MFADevice.objects.create(user=self.user, secret_enc=crypto.encrypt_text(self.old_secret, f"mfa:{self.user.id}"), confirmed_at=timezone.now())
        now = timezone.now()
        Session.objects.create(user=self.user, refresh_hash="a" * 64, created_at=now, last_used_at=now, expires_at=now, mfa_verified_at=now)

    def test_reset_mfa_replaces_device_and_revokes_sessions(self):
        captured = {}
        def fake_input(prompt):
            captured["uri"] = True
            return totp.code_for(secret_holder["s"])
        secret_holder = {}
        real_generate = totp.generate_secret
        def gen():
            secret_holder["s"] = real_generate()
            return secret_holder["s"]
        with mock.patch("apps.accounts.totp.generate_secret", gen), mock.patch("builtins.input", fake_input):
            call_command("reset_staff_mfa", "--email", "rev@example.com", stdout=StringIO())
        dev = MFADevice.objects.get(user=self.user)
        self.assertEqual(crypto.decrypt_text(dev.secret_enc, f"mfa:{self.user.id}"), secret_holder["s"])
        self.assertNotEqual(secret_holder["s"], self.old_secret)
        self.assertEqual(MFADevice.objects.filter(user=self.user).count(), 1)
        self.assertTrue(Session.objects.get().revoked_at)
        self.assertTrue(AuditLog.objects.filter(action="user.mfa_reset").exists())

    def test_reset_mfa_wrong_code_changes_nothing_and_unknown_user_fails(self):
        with mock.patch("builtins.input", lambda p: "000000"):
            with self.assertRaises(CommandError):
                call_command("reset_staff_mfa", "--email", "rev@example.com", stdout=StringIO())
        self.assertEqual(crypto.decrypt_text(MFADevice.objects.get().secret_enc, f"mfa:{self.user.id}"), self.old_secret)
        self.assertIsNone(Session.objects.get().revoked_at)
        with self.assertRaises(CommandError):
            call_command("reset_staff_mfa", "--email", "nobody@example.com")

    def test_reset_password_unlocks_and_revokes(self):
        User.objects.filter(pk=self.user.pk).update(failed_login_count=3, locked_until=timezone.now())
        new = "Another-Strong-Pass-77"
        with mock.patch("getpass.getpass", return_value=new):
            call_command("reset_staff_password", "--email", "rev@example.com", stdout=StringIO())
        u = User.objects.get(pk=self.user.pk)
        self.assertTrue(u.check_password(new))
        self.assertEqual((u.failed_login_count, u.locked_until), (0, None))
        self.assertTrue(Session.objects.get().revoked_at)
        with mock.patch("getpass.getpass", return_value="short"):
            with self.assertRaises(CommandError):
                call_command("reset_staff_password", "--email", "rev@example.com", stdout=StringIO())
