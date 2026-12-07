import re
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import RoleCode
from apps.activity import services as activity_services
from apps.activity.identifiers import ALPHABET, parse_identifier
from apps.activity.models import ActivityID
from apps.audit import services as audit
from apps.business.models import BusinessMember, MemberRole
from apps.channels.handles import normalize_handle
from apps.channels.models import DigitalAccount, OwnershipStatus
from apps.core import crypto
from apps.core.exceptions import DomainError
from apps.identity import services as identity_services
from apps.identity.models import Person
from apps.notifications.services import business_user_ids, notify
from apps.workflow.services import transition

from .models import Appeal, CaseAction, Category, Complaint, ComplaintEvidence, ComplaintStatus as CS

NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)
REF_RE = re.compile(r"^CMP-[0-9A-HJKMNP-TV-Z]{12}$")
TRANSITIONS = {
    CS.SUBMITTED: (CS.TRIAGED, CS.CLOSED),
    CS.TRIAGED: (CS.UNDER_INVESTIGATION,),
    CS.UNDER_INVESTIGATION: (CS.WAITING_FOR_EVIDENCE, CS.DECIDED),
    CS.WAITING_FOR_EVIDENCE: (CS.UNDER_INVESTIGATION,),
    CS.DECIDED: (CS.APPEALED, CS.CLOSED),
    CS.APPEALED: (CS.UNDER_INVESTIGATION, CS.DECIDED),
}
RESPONDABLE = (CS.TRIAGED, CS.UNDER_INVESTIGATION, CS.WAITING_FOR_EVIDENCE)
FINAL_VISIBLE = (CS.DECIDED, CS.APPEALED, CS.CLOSED)


def _ref():
    return "CMP-" + "".join(secrets.choice(ALPHABET) for _ in range(12))


def _move(c, to, reason, actor_id, ctx):
    transition(c, to, allowed=TRANSITIONS, reason=reason, actor_id=actor_id, entity_type="complaint",
               decision_ref=f"case:{c.reference_number}", **ctx)
    c.save()


def _action(c, actor, role, action_type, audience, note=""):
    CaseAction.objects.create(complaint=c, actor=actor if getattr(actor, "pk", None) else None, actor_role=role,
                              action_type=action_type, audience=audience, note=note)


def _is_target_member(user, c, *, manage=False):
    if not c.target_business_id:
        return False
    person = Person.objects.filter(user=user).first()
    if person is None:
        return False
    qs = BusinessMember.objects.filter(business_id=c.target_business_id, person=person, membership_status="ACTIVE")
    if manage:
        qs = qs.filter(member_role__in=(MemberRole.OWNER, MemberRole.MANAGER))
    return qs.exists()


def party_role(user, c):
    if user is None or not user.is_authenticated:
        return None
    if c.reporter_id == user.id:
        return "REPORTER"
    # طرف گزارش‌شده فقط پس از ارزیابی کارشناس از پرونده خبردار می‌شود (جلوگیری از افشای شکایت‌های بی‌پایه/اسپم)
    if c.status != CS.SUBMITTED and c.outcome != "INVALID" and _is_target_member(user, c):
        return "TARGET"
    return None


def _notify_parties(c, code, params, *, reporter=True, target=True):
    ids = []
    if reporter and c.reporter_id:
        ids.append(c.reporter_id)
    if target and c.target_business_id:
        ids.extend(business_user_ids(c.target_business_id))
    notify(ids, code, params)


# ---------- ثبت ----------
def submit(user, *, category, description, identifier="", platform="", handle="", contact="", document_ids=(), ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    user = user if (user is not None and user.is_authenticated) else None
    business, account, t_platform, t_handle = None, None, "", ""
    if identifier:
        ident = parse_identifier(identifier)
        aid = ActivityID.objects.select_related("business").filter(public_identifier=ident).first() if ident else None
        if aid is None:
            raise DomainError("TARGET_NOT_FOUND", "شناسه فعالیت یافت نشد.", 400)
        business = aid.business
    elif platform and handle:
        try:
            norm = normalize_handle(platform, handle)
        except ValueError:
            raise DomainError("INVALID_HANDLE", "شناسه یا نشانی صفحه معتبر نیست.", 400)
        account = DigitalAccount.objects.select_related("business").filter(
            platform=platform, handle=norm, ownership_status=OwnershipStatus.VERIFIED).first()
        if account:
            business = account.business
        else:  # صفحه‌ای که برای کسی تأیید نشده؛ فقط ثبت می‌شود و هیچ کسب‌وکاری درگیر نمی‌شود
            t_platform, t_handle = platform, norm
    else:
        raise DomainError("TARGET_REQUIRED", "شناسه فعالیت یا مشخصات صفحه موردنظر را وارد کنید.", 400)

    if user and business:
        person = Person.objects.filter(user=user).first()
        if person and BusinessMember.objects.filter(business=business, person=person, membership_status="ACTIVE").exists():
            raise DomainError("SELF_COMPLAINT", "ثبت شکایت علیه کسب‌وکار خودتان مجاز نیست.", 400)
        open_count = Complaint.objects.filter(reporter=user, target_business=business).exclude(
            status__in=[CS.DECIDED, CS.CLOSED]).count()
        if open_count >= settings.MAX_OPEN_COMPLAINTS_PER_TARGET:
            raise DomainError("RATE_LIMITED", "برای این کسب‌وکار چند شکایت باز دارید؛ تا پایان رسیدگی صبر کنید.", 429)
    document_ids = list(document_ids or [])
    if document_ids and user is None:
        raise DomainError("LOGIN_REQUIRED_FOR_EVIDENCE", "برای پیوست مستندات باید وارد شوید.", 400)
    docs = identity_services._own_docs(user, document_ids) if document_ids else []

    cid = uuid.uuid4()
    contact = (contact or "").strip()
    contact_enc = crypto.encrypt_text(contact, f"complaint:{cid}:contact") if (contact and user is None) else ""
    for _ in range(3):
        try:
            with transaction.atomic():
                c = Complaint.objects.create(
                    id=cid, reference_number=_ref(), reporter=user, reporter_contact_enc=contact_enc, target_business=business,
                    target_account=account, target_platform=t_platform, target_handle=t_handle, category=category,
                    description=description.strip(), priority="HIGH" if category == Category.COPIED_CERTIFICATE else "NORMAL")
                for d in docs:
                    ComplaintEvidence.objects.create(complaint=c, document=d, submitted_by=user, party="REPORTER")
                _action(c, user, "REPORTER", "SUBMITTED", "REPORTER", "شکایت ثبت شد.")
                audit.record("complaint.submitted", actor_id=user.id if user else None, entity_type="complaint", entity_id=c.id,
                             metadata={"category": category, "anonymous": user is None}, **ctx)
            break
        except IntegrityError:
            continue
    else:
        raise DomainError("SUBMIT_FAILED", "ثبت شکایت ناموفق بود؛ دوباره تلاش کنید.", 503)
    if user:
        notify([user.id], "COMPLAINT_RECEIVED", {"reference": c.reference_number})
    return c


# ---------- نمای عمومی و طرف‌ها ----------
def get_by_reference(ref):
    ref = (ref or "").strip().upper()
    c = Complaint.objects.filter(reference_number=ref).first() if REF_RE.match(ref) else None
    if c is None:
        raise NOT_FOUND
    return c


def tracking_view(c):
    """نمای عمومی: فقط وضعیت و زمان‌ها. هیچ محتوای پرونده‌ای نمایش داده نمی‌شود."""
    return {"reference_number": c.reference_number, "status": c.status, "created_at": c.created_at, "updated_at": c.updated_at}


def can_appeal(c, role, now=None):
    now = now or timezone.now()
    if c.status != CS.DECIDED or not c.decided_at or role is None:
        return None
    deadline = c.decided_at + timedelta(days=settings.APPEAL_WINDOW_DAYS)
    if now > deadline or c.appeals.filter(party=role).exists():
        return {"can_appeal": False, "deadline": deadline}
    return {"can_appeal": True, "deadline": deadline}


def party_view(c, role):
    visible = c.status in FINAL_VISIBLE
    actions = [a for a in c.actions.all() if a.audience in ("ALL", role)]
    return {
        **tracking_view(c), "my_role": role, "category": c.category, "description": c.description,
        "outcome": c.outcome if visible else "", "summary": c.party_summary if visible else "",
        "evidence_count": c.evidence.filter(party=role).count(),
        "actions": [{"type": a.action_type, "by": a.actor_role, "note": a.note, "created_at": a.created_at} for a in actions],
        "appeal": can_appeal(c, role),
    }


def respond(user, ref, text, document_ids=(), *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    text = (text or "").strip()
    if not (10 <= len(text) <= 3000):
        raise DomainError("INVALID_TEXT", "متن باید بین ۱۰ تا ۳۰۰۰ نویسه باشد.", 400)
    with transaction.atomic():
        c = Complaint.objects.select_for_update().filter(reference_number=(ref or "").upper()).first()
        role = party_role(user, c) if c else None
        if role is None:
            raise NOT_FOUND
        if role == "TARGET" and not _is_target_member(user, c, manage=True):
            raise DomainError("FORBIDDEN", "دسترسی مجاز نیست.", 403)
        if c.status not in RESPONDABLE:
            raise DomainError("NOT_ALLOWED", "در این وضعیت امکان ثبت پاسخ وجود ندارد.", 409)
        docs = identity_services._own_docs(user, document_ids) if document_ids else []
        for d in docs:
            ComplaintEvidence.objects.get_or_create(complaint=c, document=d, defaults={"submitted_by": user, "party": role})
        _action(c, user, role, "PARTY_RESPONSE", role, text)
        if c.status == CS.WAITING_FOR_EVIDENCE:
            _move(c, CS.UNDER_INVESTIGATION, "پاسخ یا مستندات طرف پرونده ثبت شد", user.id, ctx)
        audit.record("complaint.party_responded", actor_id=user.id, entity_type="complaint", entity_id=c.id,
                     metadata={"role": role, "documents": len(docs)}, **ctx)
    return c


# ---------- کارشناس ----------
def _locked(complaint_id):
    c = Complaint.objects.select_for_update(of=("self",)).filter(id=complaint_id).first()
    if c is None:
        raise NOT_FOUND
    return c


def _conflict(reviewer, c):
    if c.reporter_id == reviewer.id or _is_target_member(reviewer, c):
        raise DomainError("SELF_REVIEW_FORBIDDEN", "رسیدگی به پرونده‌ای که خودتان طرف آن هستید مجاز نیست.", 403)


def _assigned(c, reviewer):
    if c.assigned_to_id != reviewer.id:
        raise DomainError("NOT_ASSIGNED", "این پرونده به شما ارجاع نشده است.", 403)


def _appeal_reviewer(c, reviewer):
    """کارشناس تازه‌ای که اعتراض بازِ این پرونده را بررسی می‌کند، حق مشاهده (فقط‌خواندنی) دارد."""
    return (c.appeals.filter(status="OPEN").exists() and c.status == CS.APPEALED
            and reviewer.id not in (c.decided_by_id, c.assigned_to_id))


def queue(reviewer, status, page=1, size=20):
    qs = (Complaint.objects.filter(status=status).exclude(reporter=reviewer)
          .exclude(target_business__members__person__user=reviewer)
          .filter(Q(assigned_to__isnull=True) | Q(assigned_to=reviewer)).distinct().order_by("priority", "created_at"))  # HIGH قبل از NORMAL
    return qs.count(), list(qs[(page - 1) * size: page * size])


def staff_detail(reviewer, complaint_id, *, ip=None, correlation_id=""):
    c = Complaint.objects.select_related("target_business", "target_account", "reporter").prefetch_related(
        "actions", "evidence__document", "appeals").filter(id=complaint_id).first()
    if c is None:
        raise NOT_FOUND
    _conflict(reviewer, c)
    if c.assigned_to_id not in (None, reviewer.id) and not _appeal_reviewer(c, reviewer):
        raise DomainError("NOT_ASSIGNED", "این پرونده به کارشناس دیگری ارجاع شده است.", 403)
    contact = ""
    if c.reporter_contact_enc:
        contact = crypto.decrypt_text(c.reporter_contact_enc, f"complaint:{c.id}:contact")
        audit.record("complaint.contact.viewed", actor_id=reviewer.id, entity_type="complaint", entity_id=c.id, ip=ip, correlation_id=correlation_id)
    return c, contact


def triage(reviewer, complaint_id, outcome, reason, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    if outcome not in ("ACCEPT", "CLOSE_INVALID"):
        raise DomainError("INVALID_DECISION", "تصمیم نامعتبر است.", 400)
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "ثبت دلیل (حداقل ۱۰ نویسه) الزامی است.", 400)
    with transaction.atomic():
        c = _locked(complaint_id)
        _conflict(reviewer, c)
        if c.status != CS.SUBMITTED:
            raise DomainError("NOT_ALLOWED", "این شکایت در مرحله ارزیابی نیست.", 409)
        if outcome == "ACCEPT":
            c.assigned_to = reviewer
            _move(c, CS.TRIAGED, reason, reviewer.id, ctx)
            _action(c, reviewer, "STAFF", "TRIAGED", "ALL", "شکایت ارزیابی و برای رسیدگی پذیرفته شد.")
            _notify_parties(c, "COMPLAINT_AGAINST_YOU", {"reference": c.reference_number}, reporter=False)
        else:
            c.outcome, c.decided_by, c.decided_at = "INVALID", reviewer, timezone.now()
            c.party_summary = "شکایت به‌دلیل نقص یا نامعتبر بودن بسته شد."
            _move(c, CS.CLOSED, reason, reviewer.id, ctx)
            _action(c, reviewer, "STAFF", "CLOSED_INVALID", "REPORTER", c.party_summary)
            _notify_parties(c, "COMPLAINT_DECIDED", {"reference": c.reference_number, "outcome": "INVALID"}, target=False)
        audit.record("complaint.triaged", actor_id=reviewer.id, entity_type="complaint", entity_id=c.id,
                     metadata={"outcome": outcome}, **ctx)
    return c


def start(reviewer, complaint_id, *, ip=None, correlation_id=""):
    with transaction.atomic():
        c = _locked(complaint_id)
        _assigned(c, reviewer)
        _move(c, CS.UNDER_INVESTIGATION, "شروع رسیدگی", reviewer.id, {"ip": ip, "correlation_id": correlation_id})
        _action(c, reviewer, "STAFF", "INVESTIGATION_STARTED", "ALL", "رسیدگی آغاز شد.")
    return c


def request_info(reviewer, complaint_id, party, note, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    if party not in ("REPORTER", "TARGET"):
        raise DomainError("INVALID_PARTY", "طرف نامعتبر است.", 400)
    if len((note or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "شرح درخواست (حداقل ۱۰ نویسه) الزامی است.", 400)
    with transaction.atomic():
        c = _locked(complaint_id)
        _assigned(c, reviewer)
        if party == "REPORTER" and not c.reporter_id:
            raise DomainError("PARTY_UNREACHABLE", "گزارش‌دهنده ناشناس است و امکان پاسخ در سامانه ندارد.", 409)
        if party == "TARGET" and not c.target_business_id:
            raise DomainError("PARTY_UNREACHABLE", "برای این پرونده کسب‌وکار ثبت‌شده‌ای وجود ندارد.", 409)
        _move(c, CS.WAITING_FOR_EVIDENCE, note.strip(), reviewer.id, ctx)
        _action(c, reviewer, "STAFF", "INFO_REQUESTED", party, note.strip())
        _notify_parties(c, "COMPLAINT_INFO_REQUESTED", {"reference": c.reference_number},
                        reporter=(party == "REPORTER"), target=(party == "TARGET"))
    return c


def add_note(reviewer, complaint_id, text, *, ip=None, correlation_id=""):
    with transaction.atomic():
        c = _locked(complaint_id)
        _assigned(c, reviewer)
        _action(c, reviewer, "STAFF", "NOTE", "INTERNAL", (text or "").strip())
        audit.record("complaint.note_added", actor_id=reviewer.id, entity_type="complaint", entity_id=c.id, ip=ip, correlation_id=correlation_id)
    return c


def decide(reviewer, complaint_id, outcome, reason, summary, action="NONE", scope="", *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    if outcome not in ("UPHELD", "NOT_UPHELD", "INSUFFICIENT_EVIDENCE"):
        raise DomainError("INVALID_DECISION", "نتیجه نامعتبر است.", 400)
    if action not in ("NONE", "SUSPEND", "REVOKE"):
        raise DomainError("INVALID_ACTION", "اقدام نامعتبر است.", 400)
    if len((reason or "").strip()) < 20:
        raise DomainError("REASON_REQUIRED", "دلیل تصمیم (حداقل ۲۰ نویسه) الزامی است.", 400)
    if len((summary or "").strip()) < 10:
        raise DomainError("SUMMARY_REQUIRED", "خلاصه تصمیم برای طرف‌ها (حداقل ۱۰ نویسه) الزامی است.", 400)
    if action != "NONE" and outcome != "UPHELD":
        raise DomainError("ACTION_REQUIRES_UPHELD", "اقدام محدودکننده فقط با تأیید شکایت ممکن است.", 400)
    now = timezone.now()
    with transaction.atomic():
        c = _locked(complaint_id)
        _assigned(c, reviewer)
        if c.status != CS.UNDER_INVESTIGATION:
            raise DomainError("NOT_ALLOWED", "پرونده در وضعیت قابل تصمیم‌گیری نیست.", 409)
        if action != "NONE":
            aid = ActivityID.objects.filter(business_id=c.target_business_id).first() if c.target_business_id else None
            if aid is None:
                raise DomainError("NO_ACTIVITY_ID", "برای این پرونده شناسه فعالیتی وجود ندارد که قابل تعلیق یا لغو باشد.", 409)
            if action == "REVOKE" and RoleCode.ADMIN not in reviewer.role_codes():
                raise DomainError("ADMIN_REQUIRED", "لغو شناسه نیازمند تصمیم مدیر سامانه است.", 403)
            activity_services.change_status(
                reviewer, aid.public_identifier, "SUSPENDED" if action == "SUSPEND" else "REVOKED",
                f"[پرونده {c.reference_number}] {reason.strip()}", scope, decision_ref=f"case:{c.reference_number}", **ctx)
        c.outcome, c.party_summary, c.action_applied = outcome, summary.strip(), action
        c.decided_by, c.decided_at = reviewer, now
        _move(c, CS.DECIDED, reason.strip(), reviewer.id, ctx)
        _action(c, reviewer, "STAFF", "DECISION", "ALL", summary.strip())
        _notify_parties(c, "COMPLAINT_DECIDED", {"reference": c.reference_number, "outcome": outcome})
        audit.record("complaint.decided", actor_id=reviewer.id, entity_type="complaint", entity_id=c.id,
                     metadata={"outcome": outcome, "action": action}, **ctx)
    return c


def evidence_content(reviewer, complaint_id, document_id, *, ip=None, correlation_id=""):
    c = Complaint.objects.filter(id=complaint_id).first()
    if c is None:
        raise NOT_FOUND
    _conflict(reviewer, c)
    if not _appeal_reviewer(c, reviewer):
        _assigned(c, reviewer)
    ev = ComplaintEvidence.objects.select_related("document").filter(complaint=c, document_id=document_id).first()
    if ev is None:
        raise NOT_FOUND
    if ev.document.deleted_at:
        raise DomainError("DOCUMENT_PURGED", "این مدرک طبق سیاست نگهداری داده حذف شده است.", 410)
    data = identity_services.read_document_bytes(ev.document)
    audit.record("document.viewed", actor_id=reviewer.id, entity_type="document", entity_id=ev.document_id, ip=ip,
                 correlation_id=correlation_id, metadata={"complaint": str(c.id)})
    return ev.document, data


# ---------- اعتراض ----------
def file_appeal(user, ref, reason, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    if len((reason or "").strip()) < 20:
        raise DomainError("REASON_REQUIRED", "دلیل اعتراض (حداقل ۲۰ نویسه) الزامی است.", 400)
    now = timezone.now()
    try:
        with transaction.atomic():
            c = Complaint.objects.select_for_update().filter(reference_number=(ref or "").upper()).first()
            role = party_role(user, c) if c else None
            if role is None:
                raise NOT_FOUND
            if role == "TARGET" and not _is_target_member(user, c, manage=True):
                raise DomainError("FORBIDDEN", "دسترسی مجاز نیست.", 403)
            state = can_appeal(c, role, now)
            if not state or not state["can_appeal"]:
                raise DomainError("APPEAL_NOT_ALLOWED", "امکان ثبت اعتراض وجود ندارد (مهلت گذشته، پرونده در وضعیت تصمیم نیست یا قبلاً اعتراض کرده‌اید).", 409)
            appeal = Appeal.objects.create(complaint=c, filed_by=user, party=role, reason=reason.strip())
            _move(c, CS.APPEALED, f"اعتراض توسط {role}", user.id, ctx)
            _action(c, user, role, "APPEAL_FILED", "ALL", "اعتراض به نتیجه ثبت شد.")
            _notify_parties(c, "APPEAL_FILED", {"reference": c.reference_number})
            audit.record("complaint.appeal_filed", actor_id=user.id, entity_type="complaint", entity_id=c.id, metadata={"party": role}, **ctx)
    except IntegrityError:
        raise DomainError("APPEAL_NOT_ALLOWED", "قبلاً اعتراض ثبت کرده‌اید.", 409)
    return appeal


def open_appeals(reviewer):
    qs = (Appeal.objects.filter(status="OPEN").select_related("complaint")
          .exclude(complaint__reporter=reviewer).exclude(complaint__target_business__members__person__user=reviewer)
          .exclude(complaint__decided_by=reviewer).exclude(complaint__assigned_to=reviewer).distinct().order_by("filed_at"))
    return list(qs[:100])


def decide_appeal(reviewer, appeal_id, decision, reason, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    if decision not in ("ACCEPT", "REJECT"):
        raise DomainError("INVALID_DECISION", "تصمیم نامعتبر است.", 400)
    if len((reason or "").strip()) < 20:
        raise DomainError("REASON_REQUIRED", "دلیل تصمیم (حداقل ۲۰ نویسه) الزامی است.", 400)
    now = timezone.now()
    with transaction.atomic():
        appeal = Appeal.objects.select_for_update(of=("self",)).select_related("complaint").filter(id=appeal_id).first()
        if appeal is None:
            raise NOT_FOUND
        c = _locked(appeal.complaint_id)
        _conflict(reviewer, c)
        if reviewer.id in (c.decided_by_id, c.assigned_to_id):
            raise DomainError("FRESH_REVIEWER_REQUIRED", "اعتراض باید توسط کارشناسی غیر از رسیدگی‌کننده اولیه بررسی شود.", 403)
        if appeal.status != "OPEN" or c.status != CS.APPEALED:
            raise DomainError("NOT_ALLOWED", "این اعتراض در وضعیت قابل تصمیم‌گیری نیست.", 409)
        appeal.status, appeal.decision, appeal.decision_reason = "DECIDED", decision, reason.strip()
        appeal.decided_by, appeal.decided_at = reviewer, now
        appeal.save()
        if decision == "ACCEPT":
            c.assigned_to = reviewer  # بازبینی با نگاه تازه
            _move(c, CS.UNDER_INVESTIGATION, f"پذیرش اعتراض: {reason.strip()}", reviewer.id, ctx)
            _action(c, reviewer, "STAFF", "APPEAL_ACCEPTED", "ALL", "اعتراض پذیرفته شد و پرونده دوباره بررسی می‌شود. اقدام‌های قبلی تا نتیجه جدید باید توسط کارشناس بازبینی شوند.")
        else:
            _move(c, CS.DECIDED, f"رد اعتراض و ابقای تصمیم: {reason.strip()}", reviewer.id, ctx)
            _action(c, reviewer, "STAFF", "APPEAL_REJECTED", "ALL", "اعتراض رد شد و تصمیم قبلی پابرجاست.")
        _notify_parties(c, "APPEAL_DECIDED", {"reference": c.reference_number, "outcome": decision})
        audit.record("complaint.appeal_decided", actor_id=reviewer.id, entity_type="complaint", entity_id=c.id,
                     metadata={"decision": decision}, **ctx)
    return appeal


def close_decided():
    """پرونده‌های تصمیم‌گرفته‌شده را پس از پایان مهلت اعتراض و بدون اعتراض باز می‌بندد."""
    cutoff = timezone.now() - timedelta(days=settings.APPEAL_WINDOW_DAYS)
    count = 0
    for c0 in Complaint.objects.filter(status=CS.DECIDED, decided_at__lte=cutoff):
        with transaction.atomic():
            c = _locked(c0.id)
            if c.status == CS.DECIDED and not c.appeals.filter(status="OPEN").exists():
                _move(c, CS.CLOSED, "پایان مهلت اعتراض", None, {})
                _action(c, None, "SYSTEM", "CLOSED", "ALL", "مهلت اعتراض پایان یافت و پرونده بسته شد.")
                _notify_parties(c, "COMPLAINT_CLOSED", {"reference": c.reference_number})
                count += 1
    return count
