from rest_framework import serializers

from .models import DocumentKind, PersonType


class PersonInSerializer(serializers.Serializer):
    person_type = serializers.ChoiceField(choices=PersonType.values)
    display_name = serializers.CharField(min_length=2, max_length=120)


class IdentityInSerializer(serializers.Serializer):
    legal_name = serializers.CharField(min_length=2, max_length=200)
    national_id = serializers.CharField(max_length=20)
    address = serializers.CharField(max_length=500, allow_blank=True, required=False, default="")
    registration_no = serializers.CharField(max_length=50, allow_blank=True, required=False, default="")


class DocumentUploadSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=DocumentKind.values)
    file = serializers.FileField(allow_empty_file=False)


class VerificationCreateSerializer(serializers.Serializer):
    document_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=20)
    liveness_id = serializers.UUIDField()


class SupplementSerializer(serializers.Serializer):
    document_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=20)
    note = serializers.CharField(max_length=500, allow_blank=True, required=False, default="")


class DecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["APPROVE", "REJECT", "REQUEST_INFO"])
    reason = serializers.CharField(max_length=1000)
