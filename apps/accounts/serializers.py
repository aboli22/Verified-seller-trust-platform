import re

from rest_framework import serializers

from .services_otp import normalize_digits, normalize_phone


class PhoneSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=20)

    def validate_phone(self, value):
        try:
            return normalize_phone(value)
        except ValueError:
            raise serializers.ValidationError("شماره موبایل معتبر نیست.", code="invalid_phone")


class OtpVerifySerializer(PhoneSerializer):
    code = serializers.CharField(max_length=10)

    def validate_code(self, value):
        value = normalize_digits(value).strip()
        if not re.fullmatch(r"\d{6}", value):
            raise serializers.ValidationError("کد باید ۶ رقم باشد.", code="invalid_code")
        return value


class MeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    phone = serializers.CharField()
    email = serializers.EmailField(allow_null=True)
    account_status = serializers.CharField()
    roles = serializers.SerializerMethodField()

    def get_roles(self, obj):
        return sorted(obj.role_codes())


class StaffLoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class StaffMfaSerializer(serializers.Serializer):
    mfa_token = serializers.CharField(max_length=2048)
    code = serializers.CharField(max_length=10)

    def validate_code(self, value):
        value = normalize_digits(value).strip()
        if not re.fullmatch(r"\d{6}", value):
            raise serializers.ValidationError("کد باید ۶ رقم باشد.", code="invalid_code")
        return value
