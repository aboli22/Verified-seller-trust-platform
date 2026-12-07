from rest_framework import serializers

from .handles import PLATFORMS
from .models import ChallengeMethod


class AccountCreateSerializer(serializers.Serializer):
    platform = serializers.ChoiceField(choices=PLATFORMS)
    handle = serializers.CharField(max_length=300)


class VerificationStartSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=ChallengeMethod.values)


class RemoveSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")


class ResponseSerializer(serializers.Serializer):
    text = serializers.CharField(min_length=10, max_length=2000)


class CheckDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["CONFIRM", "REJECT"])
    reason = serializers.CharField(max_length=1000)


class DisputeDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["CLAIMANT_WINS", "EXISTING_WINS"])
    reason = serializers.CharField(max_length=1000)
