from rest_framework import serializers

from apps.channels.handles import PLATFORMS

from .models import Category


class SubmitSerializer(serializers.Serializer):
    category = serializers.ChoiceField(choices=Category.values)
    description = serializers.CharField(min_length=20, max_length=3000)
    identifier = serializers.CharField(max_length=40, allow_blank=True, required=False, default="")
    platform = serializers.ChoiceField(choices=PLATFORMS, allow_blank=True, required=False, default="")
    handle = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")
    contact = serializers.CharField(max_length=100, allow_blank=True, required=False, default="")
    document_ids = serializers.ListField(child=serializers.UUIDField(), max_length=10, required=False, default=list)


class RespondSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=3000)
    document_ids = serializers.ListField(child=serializers.UUIDField(), max_length=10, required=False, default=list)


class AppealSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000)


class TriageSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=["ACCEPT", "CLOSE_INVALID"])
    reason = serializers.CharField(max_length=1000)


class RequestInfoSerializer(serializers.Serializer):
    party = serializers.ChoiceField(choices=["REPORTER", "TARGET"])
    note = serializers.CharField(max_length=1000)


class NoteSerializer(serializers.Serializer):
    text = serializers.CharField(min_length=3, max_length=2000)


class DecisionSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=["UPHELD", "NOT_UPHELD", "INSUFFICIENT_EVIDENCE"])
    reason = serializers.CharField(max_length=3000)
    summary = serializers.CharField(max_length=1000)
    action = serializers.ChoiceField(choices=["NONE", "SUSPEND", "REVOKE"], required=False, default="NONE")
    scope = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")


class AppealDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["ACCEPT", "REJECT"])
    reason = serializers.CharField(max_length=3000)
