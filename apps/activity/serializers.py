from rest_framework import serializers


class StatusChangeSerializer(serializers.Serializer):
    to_status = serializers.ChoiceField(choices=["ACTIVE", "SUSPENDED", "REVOKED"])
    reason = serializers.CharField(max_length=1000)
    scope = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")
