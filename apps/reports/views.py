"""گزارش‌های مدیریتی و مشاهده ممیزی. فقط تجمیع‌های آماری؛ هیچ داده شخصی (نام، شماره، کد ملی) در خروجی نیست."""
from datetime import datetime, time, timedelta, timezone as dt_tz

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RoleCode, User
from apps.accounts.permissions import require_roles
from apps.activity.models import ActivityID
from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.business.models import Business
from apps.channels.models import DigitalAccount, OwnershipDispute
from apps.complaints.models import Appeal, Complaint
from apps.core.exceptions import DomainError
from apps.core.utils import client_ip
from apps.identity.models import Person, VerificationRequest
from apps.partners.models import ApiClient, ApiUsageDaily

READ_ROLES = require_roles(RoleCode.ADMIN, RoleCode.AUDITOR)


def _by(qs, field):
    return {row[field]: row["n"] for row in qs.values(field).annotate(n=Count("pk"))}


def _avg_hours(qs, end, start):
    value = qs.aggregate(a=Avg(ExpressionWrapper(F(end) - F(start), output_field=DurationField())))["a"]
    return round(value.total_seconds() / 3600, 2) if value else None


class SummaryView(APIView):
    permission_classes = [READ_ROLES]

    def get(self, request):
        now = timezone.now()
        decided = Complaint.objects.filter(decided_at__isnull=False)
        data = {
            "generated_at": now,
            "users_total": User.objects.count(),
            "persons_by_verification_status": _by(Person.objects, "verification_status"),
            "verification_requests": {
                "by_status": _by(VerificationRequest.objects, "status"),
                "avg_decision_hours": _avg_hours(VerificationRequest.objects.filter(decision_at__isnull=False), "decision_at", "submitted_at"),
            },
            "businesses": {"total": Business.objects.count(), "by_type": _by(Business.objects, "business_type")},
            "digital_accounts_by_status": _by(DigitalAccount.objects, "ownership_status"),
            "ownership_disputes_open": OwnershipDispute.objects.filter(status="OPEN").count(),
            "activity_ids": {"by_stored_status": _by(ActivityID.objects, "status"),
                             "active_past_expiry": ActivityID.objects.filter(status="ACTIVE", expires_at__lte=now).count()},
            "complaints": {
                "by_status": _by(Complaint.objects, "status"), "by_category": _by(Complaint.objects, "category"),
                "open": Complaint.objects.exclude(status__in=["DECIDED", "CLOSED"]).count(),
                "by_outcome": _by(decided, "outcome"), "avg_resolution_hours": _avg_hours(decided, "decided_at", "created_at"),
            },
            "appeals_open": Appeal.objects.filter(status="OPEN").count(),
            "api_clients": {
                "by_status": _by(ApiClient.objects, "client_status"),
                "calls_last_30_days": ApiUsageDaily.objects.filter(day__gte=now.date() - timedelta(days=30)).aggregate(n=Sum("calls"))["n"] or 0,
            },
        }
        audit.record("report.viewed", actor_id=request.user.id, entity_type="report", entity_id="summary",
                     ip=client_ip(request), correlation_id=request.correlation_id)
        return Response(data)


def _parse_bound(value, end=False):
    if not value:
        return None
    dt = parse_datetime(value)
    if dt is None:
        day = parse_date(value)
        if day is None:
            raise DomainError("VALIDATION_ERROR", "قالب تاریخ نامعتبر است.", 400)
        dt = datetime.combine(day, time.max if end else time.min)
    return dt if dt.tzinfo else dt.replace(tzinfo=dt_tz.utc)


class AuditLogListView(APIView):
    permission_classes = [READ_ROLES]

    def get(self, request):
        p = request.query_params
        qs = AuditLog.objects.all()
        if p.get("action_prefix"):
            qs = qs.filter(action__startswith=p["action_prefix"][:64])
        if p.get("entity_type"):
            qs = qs.filter(entity_type=p["entity_type"][:64])
        if p.get("entity_id"):
            qs = qs.filter(entity_id=p["entity_id"][:64])
        if p.get("actor_id"):
            try:
                import uuid
                qs = qs.filter(actor_id=uuid.UUID(p["actor_id"]))
            except ValueError:
                raise DomainError("VALIDATION_ERROR", "شناسه عامل نامعتبر است.", 400)
        since, until = _parse_bound(p.get("from")), _parse_bound(p.get("to"), end=True)
        if since:
            qs = qs.filter(created_at__gte=since)
        if until:
            qs = qs.filter(created_at__lte=until)
        try:
            page = max(int(p.get("page", 1)), 1)
            size = min(max(int(p.get("page_size", 50)), 1), 100)
        except ValueError:
            raise DomainError("VALIDATION_ERROR", "صفحه‌بندی نامعتبر است.", 400)
        rows = list(qs.order_by("-id")[(page - 1) * size: page * size])
        audit.record("audit.viewed", actor_id=request.user.id, entity_type="audit", entity_id="list",
                     ip=client_ip(request), correlation_id=request.correlation_id, metadata={"filters": sorted(k for k in p if k not in ("page", "page_size"))})
        return Response({"page": page, "results": [
            {"id": r.id, "created_at": r.created_at, "actor_id": str(r.actor_id) if r.actor_id else None, "action": r.action,
             "entity_type": r.entity_type, "entity_id": r.entity_id, "ip": r.ip, "correlation_id": r.correlation_id,
             "metadata": r.metadata} for r in rows]})


class AuditVerifyView(APIView):
    permission_classes = [require_roles(RoleCode.ADMIN)]  # پیمایش کل زنجیره سنگین است؛ فقط مدیر

    def get(self, request):
        ok, bad_id = audit.verify_chain()
        audit.record("audit.verified", actor_id=request.user.id, entity_type="audit", entity_id="chain",
                     ip=client_ip(request), correlation_id=request.correlation_id, metadata={"ok": ok})
        return Response({"ok": ok, "first_bad_id": bad_id})
