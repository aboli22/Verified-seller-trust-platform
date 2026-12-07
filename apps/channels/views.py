from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import RoleCode
from apps.accounts.permissions import require_roles
from apps.core.utils import client_ip
from apps.workflow.models import StatusHistory

from . import services as svc
from .handles import canonical_url
from .serializers import (AccountCreateSerializer, CheckDecisionSerializer, DisputeDecisionSerializer, RemoveSerializer,
                          ResponseSerializer, VerificationStartSerializer)


def _ctx(request):
    return {"ip": client_ip(request), "correlation_id": request.correlation_id}


class AccountListCreateView(APIView):
    def get(self, request, business_id):
        return Response([svc.account_view(a) for a in svc.list_accounts(request.user, business_id)])

    def post(self, request, business_id):
        s = AccountCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        acc = svc.add_account(request.user, business_id, s.validated_data["platform"], s.validated_data["handle"], **_ctx(request))
        acc = type(acc).objects.prefetch_related("challenges").get(pk=acc.pk)
        return Response(svc.account_view(acc), status=201)


class VerificationStartView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "channel_verify"

    def post(self, request, account_id):
        s = VerificationStartSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        ch, acc = svc.start_verification(request.user, account_id, s.validated_data["method"], **_ctx(request))
        return Response({"challenge_id": str(ch.id), "method": ch.method, "expires_at": ch.expires_at,
                         "instructions": svc.instructions_for(ch, acc)}, status=201)


class VerificationCheckView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "channel_verify"

    def post(self, request, account_id):
        return Response(svc.check_verification(request.user, account_id, **_ctx(request)))


class AccountRemoveView(APIView):
    def post(self, request, account_id):
        s = RemoveSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        acc = svc.remove_account(request.user, account_id, s.validated_data["reason"], **_ctx(request))
        return Response({"id": str(acc.id), "ownership_status": acc.ownership_status})


class DisputeListView(APIView):
    def get(self, request):
        out = []
        for d in svc.list_disputes(request.user):
            _, role = svc.dispute_for_party(request.user, d.id)
            out.append(svc.dispute_party_view(d, role))
        return Response(out)


class DisputeDetailView(APIView):
    def get(self, request, dispute_id):
        d, role = svc.dispute_for_party(request.user, dispute_id)
        return Response(svc.dispute_party_view(d, role))


class DisputeResponseView(APIView):
    def post(self, request, dispute_id):
        s = ResponseSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = svc.respond_dispute(request.user, dispute_id, s.validated_data["text"], **_ctx(request))
        return Response({"id": str(d.id), "responded_at": d.responded_at})


# ---------- کارشناس ----------
class _Reviewer(APIView):
    permission_classes = [require_roles(RoleCode.ID_REVIEWER)]


class StaffCheckQueueView(_Reviewer):
    def get(self, request):
        return Response([{"id": str(c.id), "platform": c.account.platform, "handle": c.account.handle,
                          "url": canonical_url(c.account.platform, c.account.handle), "expected_code": c.token,
                          "submitted_at": c.submitted_at, "account_status": c.account.ownership_status,
                          "business_name": c.account.business.name} for c in svc.check_queue(request.user)])


class StaffCheckDecisionView(_Reviewer):
    def post(self, request, challenge_id):
        s = CheckDecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        outcome = svc.review_channel_check(request.user, challenge_id, s.validated_data["decision"], s.validated_data["reason"], **_ctx(request))
        return Response({"outcome": outcome})


def _staff_dispute(d):
    c, e = d.claimant_account, d.existing_account
    return {"id": str(d.id), "status": d.status, "platform": c.platform, "handle": c.handle,
            "claimant_proof_passed": d.claimant_proof_passed, "existing_response": d.existing_response, "opened_at": d.opened_at,
            "claimant": {"business": c.business.name, "owner": c.business.owner_person.display_name, "account_status": c.ownership_status,
                         "method": c.verification_method},
            "existing": {"business": e.business.name, "owner": e.business.owner_person.display_name, "account_status": e.ownership_status,
                         "verified_at": e.verified_at}}


class StaffDisputeListView(_Reviewer):
    def get(self, request):
        return Response([_staff_dispute(d) for d in svc.open_disputes()])


class StaffDisputeDetailView(_Reviewer):
    def get(self, request, dispute_id):
        d = svc.get_dispute(dispute_id)
        data = _staff_dispute(d)
        data["history"] = list(StatusHistory.objects.filter(
            entity_type="digital_account", entity_id__in=[str(d.claimant_account_id), str(d.existing_account_id)]
        ).values("entity_id", "from_status", "to_status", "reason", "created_at"))
        return Response(data)


class StaffDisputeDecisionView(_Reviewer):
    def post(self, request, dispute_id):
        s = DisputeDecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = svc.decide_dispute(request.user, dispute_id, s.validated_data["decision"], s.validated_data["reason"], **_ctx(request))
        return Response({"id": str(d.id), "decision": d.decision})
