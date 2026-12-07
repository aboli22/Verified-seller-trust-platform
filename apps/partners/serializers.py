from rest_framework import serializers

from .models import SCOPES


class ClientCreateSerializer(serializers.Serializer):
    client_name = serializers.CharField(min_length=3, max_length=120)
    scopes = serializers.ListField(child=serializers.ChoiceField(choices=SCOPES), min_length=1, max_length=len(SCOPES))
    rate_limit_per_min = serializers.IntegerField(min_value=1, max_value=600, required=False, default=60)
    allowed_ips = serializers.ListField(child=serializers.CharField(max_length=64), max_length=20, required=False, default=list)
    expires_in_days = serializers.IntegerField(min_value=1, max_value=730, required=False, allow_null=True, default=None)


class ClientStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ACTIVE", "SUSPENDED", "REVOKED"])
    reason = serializers.CharField(max_length=500)
