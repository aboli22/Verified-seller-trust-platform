import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models


class RoleCode:
    PUBLIC_USER = "PUBLIC_USER"
    OWNER = "OWNER"
    ID_REVIEWER = "ID_REVIEWER"
    CASE_REVIEWER = "CASE_REVIEWER"
    ADMIN = "ADMIN"
    AUDITOR = "AUDITOR"

    ALL = [PUBLIC_USER, OWNER, ID_REVIEWER, CASE_REVIEWER, ADMIN, AUDITOR]
    # نقش‌های کارمندی: ورود فقط با OTP برایشان کافی نیست (رمز + MFA، در مرحله بعد).
    STAFF = frozenset({ID_REVIEWER, CASE_REVIEWER, ADMIN, AUDITOR})


class AccountStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "فعال"
    LOCKED = "LOCKED", "قفل‌شده"
    DISABLED = "DISABLED", "غیرفعال"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, phone, **extra):
        user = self.model(phone=phone, **extra)
        user.set_unusable_password()
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=16, unique=True)  # E.164، مثل +989121234567
    email = models.EmailField(null=True, blank=True, unique=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    account_status = models.CharField(max_length=16, choices=AccountStatus.choices, default=AccountStatus.ACTIVE)
    mfa_enabled = models.BooleanField(default=False)
    failed_login_count = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = []
    objects = UserManager()

    class Meta:
        db_table = "users"

    @property
    def is_active(self):
        return self.account_status == AccountStatus.ACTIVE

    def role_codes(self):
        if not hasattr(self, "_role_codes"):
            self._role_codes = set(self.user_roles.values_list("role__code", flat=True))
        return self._role_codes

    def is_staff_user(self):
        return bool(self.role_codes() & RoleCode.STAFF)


class Role(models.Model):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=64)

    class Meta:
        db_table = "roles"


class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="user_roles")
    granted_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_roles"
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="uniq_user_role")]


class OTPChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=16, db_index=True)
    code_hash = models.CharField(max_length=64)  # HMAC-SHA256؛ خود کد هرگز ذخیره نمی‌شود
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "otp_challenges"
        indexes = [models.Index(fields=["phone", "created_at"])]


class Session(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    refresh_hash = models.CharField(max_length=64, unique=True)
    prev_refresh_hash = models.CharField(max_length=64, blank=True, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField()
    last_used_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    mfa_verified_at = models.DateTimeField(null=True, blank=True)  # برای عملیات حساس کارمندان (مرحله بعد)

    class Meta:
        db_table = "sessions"


class MFADevice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mfa_devices")
    device_type = models.CharField(max_length=16, default="TOTP")
    secret_enc = models.TextField()  # رمزنگاری‌شده با AES-GCM؛ AAD = شناسه کاربر
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_used_step = models.BigIntegerField(default=0)  # ضد بازپخش کد TOTP
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "mfa_devices"
