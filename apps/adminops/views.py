from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AccountStatus, RoleCode
from apps.accounts.permissions import require_roles
from apps.core.utils import client_ip

from . import services as svc


def _ctx(request):
    return {"ip": client_ip(request), "correlation_id": request.correlation_id}


class StatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=AccountStatus.values)
    reason = serializers.CharField(max_length=500)


class RoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=sorted(RoleCode.STAFF))
    action = serializers.ChoiceField(choices=["GRANT", "REVOKE"])
    reason = serializers.CharField(max_length=500)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class _Admin(APIView):
    permission_classes = [require_roles(RoleCode.ADMIN)]


class UserListView(_Admin):
    def get(self, request):
        try:
            page = max(int(request.query_params.get("page", 1)), 1)
        except ValueError:
            page = 1
        total, rows = svc.list_users(request.query_params.get("query", ""), page)
        return Response({"total": total, "page": page, "results": [svc.user_view(u) for u in rows]})


class UserStatusView(_Admin):
    def post(self, request, user_id):
        s = StatusSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(svc.user_view(svc.set_status(request.user, user_id, s.validated_data["status"], s.validated_data["reason"], **_ctx(request))))


class UserRoleView(_Admin):
    def post(self, request, user_id):
        s = RoleSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        return Response(svc.user_view(svc.change_role(request.user, user_id, d["role"], d["action"], d["reason"], **_ctx(request))))


class UserSessionsRevokeView(_Admin):
    def post(self, request, user_id):
        s = ReasonSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response({"revoked": svc.revoke_sessions(request.user, user_id, s.validated_data["reason"], **_ctx(request))})
