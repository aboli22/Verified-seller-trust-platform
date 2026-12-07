from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.utils import client_ip
from apps.identity.models import Person

from . import services as svc
from .models import Business
from .serializers import BusinessCreateSerializer, BusinessUpdateSerializer, DisclosureSerializer


def _ctx(request):
    return {"ip": client_ip(request), "correlation_id": request.correlation_id}


def _data(b):
    consent = {d.field_code: d.consent_given for d in b.disclosures.all()}
    return {"id": str(b.id), "name": b.name, "business_type": b.business_type, "description": b.description,
            "public_phone": b.public_phone, "public_address": b.public_address, "status": b.status,
            "disclosure_consent": consent, "created_at": b.created_at}


class BusinessListCreateView(APIView):
    def get(self, request):
        person = Person.objects.filter(user=request.user).first()
        qs = (Business.objects.filter(members__person=person, members__membership_status="ACTIVE")
              .prefetch_related("disclosures").order_by("-created_at")[:100]) if person else []
        return Response([_data(b) for b in qs])

    def post(self, request):
        s = BusinessCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        biz = svc.create_business(request.user, **s.validated_data, **_ctx(request))
        return Response(_data(biz), status=201)


class BusinessDetailView(APIView):
    def get(self, request, business_id):
        return Response(_data(svc.member_business(request.user, business_id)))

    def patch(self, request, business_id):
        s = BusinessUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        biz = svc.update_business(request.user, business_id, dict(s.validated_data), **_ctx(request))
        return Response(_data(biz))


class BusinessDisclosureView(APIView):
    def put(self, request, business_id):
        s = DisclosureSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        svc.set_disclosure(request.user, business_id, s.validated_data["field"], s.validated_data["consent"], **_ctx(request))
        return Response({"saved": True})
