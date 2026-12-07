from rest_framework import serializers

from .models import BusinessType, DisclosureField


class BusinessCreateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=120)
    business_type = serializers.ChoiceField(choices=BusinessType.values)
    description = serializers.CharField(max_length=1000, allow_blank=True, required=False, default="")
    public_phone = serializers.CharField(max_length=20, allow_blank=True, required=False, default="")
    public_address = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")


class BusinessUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=120, required=False)
    business_type = serializers.ChoiceField(choices=BusinessType.values, required=False)
    description = serializers.CharField(max_length=1000, allow_blank=True, required=False)
    public_phone = serializers.CharField(max_length=20, allow_blank=True, required=False)
    public_address = serializers.CharField(max_length=300, allow_blank=True, required=False)


class DisclosureSerializer(serializers.Serializer):
    field = serializers.ChoiceField(choices=DisclosureField.values)
    consent = serializers.BooleanField()
