import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.core import crypto
from apps.core.exceptions import DomainError
from apps.notifications.services import notify
from apps.workflow.services import transition

from .models import (Document, DocumentKind, LivenessChallenge, Person, PersonIdentityPrivate, PersonType,
                     VerificationRequest, VStatus)
from .clamd import ScannerError
from .scanning import get_scanner
from .storage import LocalPrivateStorage
from .validators import normalize_national_id, sniff_mime

PERSON_TRANSITIONS = {
    "DRAFT": ("PENDING_VERIFICATION",),
    "REJECTED": ("PENDING_VERIFICATION",),
    "PENDING_VERIFICATION": ("VERIFIED", "REJECTED", "NEEDS_MORE_INFO"),
    "NEEDS_MORE_INFO": ("PENDING_VERIFICATION",),
}
REQUEST_TRANSITIONS = {
    "PENDING_VERIFICATION": ("VERIFIED", "REJECTED", "NEEDS_MORE_INFO"),
    "NEEDS_MORE_INFO": ("PENDING_VERIFICATION",),
}
REQUIRED_DOCS = {
    PersonType.NATURAL: {DocumentKind.ID_CARD, DocumentKind.FACE_MEDIA},
    PersonType.LEGAL: {DocumentKind.ID_CARD, DocumentKind.FACE_MEDIA, DocumentKind.BUSINESS_LICENSE, DocumentKind.AUTHORITY_LETTER},
}
DECISIONS = {"APPROVE": "VERIFIED", "REJECT": "REJECTED", "REQUEST_INFO": "NEEDS_MORE_INFO"}
LIVENESS_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # بدون حروف/ارقام شبیه هم
NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)


def _aad(person_id, field):
    return f"person:{person_id}:{field}"


# ---------- شخص و هویت ----------
def upsert_person(user, person_type, display_name, *, ip=None, correlation_id=""):
    with transaction.atomic():
        person = Person.objects.select_for_update().filter(user=user).first()
        if person is None:
            person = Person.objects.create(user=user, person_type=person_type, display_name=display_name)
            audit.record("person.created", actor_id=user.id, entity_type="person", entity_id=person.id, ip=ip, correlation_id=correlation_id)
        else:
            if person.verification_status in (VStatus.PENDING_VERIFICATION, VStatus.VERIFIED):
                raise DomainError("PERSON_LOCKED", "اطلاعات در حال بررسی یا تأییدشده است و از این مسیر قابل تغییر نیست.", 409)
            person.person_type, person.display_name = person_type, display_name
            person.save(update_fields=["person_type", "display_name", "updated_at"])
            audit.record("person.updated", actor_id=user.id, entity_type="person", entity_id=person.id, ip=ip, correlation_id=correlation_id)
    return person


def upsert_identity(user, *, legal_name, national_id, address="", registration_no="", ip=None, correlation_id=""):
    person = Person.objects.filter(user=user).first()
    if person is None:
        raise DomainError("PERSON_REQUIRED", "ابتدا پروفایل شخص را تکمیل کنید.", 409)
    if person.verification_status in (VStatus.PENDING_VERIFICATION, VStatus.VERIFIED):
        raise DomainError("PERSON_LOCKED", "اطلاعات در حال بررسی یا تأییدشده است و از این مسیر قابل تغییر نیست.", 409)
    if person.person_type == PersonType.NATURAL:
        try:
            nid = normalize_national_id(national_id)
        except ValueError:
            raise DomainError("INVALID_NATIONAL_ID", "کد ملی معتبر نیست.", 400)
    else:  # شناسه ملی شخص حقوقی ۱۱ رقم؛ الگوریتم رقم کنترل در فاز بعد افزوده می‌شود
        from apps.accounts.services_otp import normalize_digits
        nid = normalize_digits(national_id).strip()
        if not (nid.isdigit() and len(nid) == 11):
            raise DomainError("INVALID_NATIONAL_ID", "شناسه ملی شخص حقوقی باید ۱۱ رقم باشد.", 400)
        if not registration_no.strip():
            raise DomainError("REGISTRATION_REQUIRED", "شماره ثبت برای شخص حقوقی الزامی است.", 400)
    h = crypto.blind_index(nid, "national_id")
    conflict = PersonIdentityPrivate.objects.filter(national_id_hash=h).exclude(person=person).exists()
    try:
        if not conflict:
            with transaction.atomic():
                PersonIdentityPrivate.objects.update_or_create(
                    person=person,
                    defaults={
                        "legal_name_enc": crypto.encrypt_text(legal_name.strip(), _aad(person.id, "legal_name")),
                        "national_id_enc": crypto.encrypt_text(nid, _aad(person.id, "national_id")),
                        "national_id_hash": h,
                        "address_enc": crypto.encrypt_text(address.strip(), _aad(person.id, "address")) if address.strip() else "",
                        "registration_no_enc": crypto.encrypt_text(registration_no.strip(), _aad(person.id, "registration_no")) if registration_no.strip() else "",
                    },
                )
    except IntegrityError:
        conflict = True
    if conflict:
        audit.record("identity.duplicate_national_id", actor_id=user.id, entity_type="person", entity_id=person.id, ip=ip, correlation_id=correlation_id)
        raise DomainError("IDENTITY_CONFLICT", "این هویت قبلاً در سامانه ثبت شده است. در صورت اختلاف، از بخش پشتیبانی پیگیری کنید.", 409)
    audit.record("identity.saved", actor_id=user.id, entity_type="person", entity_id=person.id, ip=ip, correlation_id=correlation_id)
    return person


def read_identity(person):
    ident = person.identity
    return {
        "legal_name": crypto.decrypt_text(ident.legal_name_enc, _aad(person.id, "legal_name")),
        "national_id": crypto.decrypt_text(ident.national_id_enc, _aad(person.id, "national_id")),
        "address": crypto.decrypt_text(ident.address_enc, _aad(person.id, "address")) if ident.address_enc else "",
        "registration_no": crypto.decrypt_text(ident.registration_no_enc, _aad(person.id, "registration_no")) if ident.registration_no_enc else "",
    }


# ---------- اسناد ----------
def _doc_aad(doc_id):
    return f"document:{doc_id}"


def upload_document(user, uploaded, kind, *, ip=None, correlation_id=""):
    if kind not in DocumentKind.values:
        raise DomainError("INVALID_KIND", "نوع مدرک معتبر نیست.", 400)
    if uploaded.size <= 0:
        raise DomainError("EMPTY_FILE", "فایل خالی است.", 400)
    if uploaded.size > settings.DOCUMENT_MAX_BYTES:
        raise DomainError("FILE_TOO_LARGE", "حجم فایل بیش از حد مجاز است.", 413)
    if Document.objects.filter(owner=user, deleted_at__isnull=True).count() >= settings.DOCUMENT_MAX_PER_USER:
        raise DomainError("QUOTA_EXCEEDED", "سقف تعداد فایل‌ها پر شده است.", 409)
    data = uploaded.read()
    mime = sniff_mime(data[:16])
    allowed = {"application/pdf", "image/jpeg", "image/png"}
    if kind == DocumentKind.FACE_MEDIA:
        allowed |= {"video/mp4", "video/webm"}
    if mime not in allowed:
        raise DomainError("UNSUPPORTED_FILE", "نوع فایل مجاز نیست.", 415)
    try:
        clean = get_scanner().is_clean(data)
    except ScannerError:
        raise DomainError("SCANNER_UNAVAILABLE", "بررسی امنیتی فایل در حال حاضر ممکن نیست؛ کمی بعد دوباره تلاش کنید.", 503)
    if not clean:
        audit.record("document.rejected_by_scanner", actor_id=user.id, entity_type="user", entity_id=user.id, ip=ip, correlation_id=correlation_id)
        raise DomainError("FILE_REJECTED", "فایل پذیرفته نشد.", 422)
    import hashlib
    doc_id = uuid.uuid4()
    key = secrets.token_hex(32) + ".bin"
    blob = crypto.encrypt_bytes(data, _doc_aad(doc_id).encode())
    with transaction.atomic():
        doc = Document.objects.create(id=doc_id, owner=user, kind=kind, storage_key=key, sha256=hashlib.sha256(data).hexdigest(),
                                      mime=mime, size=len(data))
        LocalPrivateStorage().save(key, blob)
        audit.record("document.uploaded", actor_id=user.id, entity_type="document", entity_id=doc.id, ip=ip,
                     correlation_id=correlation_id, metadata={"kind": kind, "mime": mime, "size": len(data)})
    return doc


def read_document_bytes(doc):
    return crypto.decrypt_bytes(LocalPrivateStorage().read(doc.storage_key), _doc_aad(doc.id).encode())


# ---------- درخواست احراز ----------
def issue_liveness(user, *, ip=None, correlation_id=""):
    now = timezone.now()
    ch = LivenessChallenge.objects.create(
        user=user, code="".join(secrets.choice(LIVENESS_ALPHABET) for _ in range(6)),
        created_at=now, expires_at=now + timedelta(seconds=settings.LIVENESS_TTL_SECONDS),
    )
    audit.record("liveness.issued", actor_id=user.id, entity_type="liveness", entity_id=ch.id, ip=ip, correlation_id=correlation_id)
    return ch


def _own_docs(user, ids):
    ids = set(ids)
    docs = list(Document.objects.filter(id__in=ids, owner=user, deleted_at__isnull=True))
    if len(docs) != len(ids):
        raise DomainError("DOCUMENT_INVALID", "مدرک نامعتبر است.", 400)
    return docs


def submit_verification(user, document_ids, liveness_id, *, ip=None, correlation_id=""):
    now = timezone.now()
    try:
        with transaction.atomic():
            person = Person.objects.select_for_update().filter(user=user).first()
            if person is None or not PersonIdentityPrivate.objects.filter(person=person).exists():
                raise DomainError("IDENTITY_REQUIRED", "ابتدا اطلاعات هویتی را ثبت کنید.", 409)
            if person.verification_status not in (VStatus.DRAFT, VStatus.REJECTED):
                raise DomainError("NOT_SUBMITTABLE", "در این وضعیت امکان ثبت درخواست جدید نیست.", 409)
            docs = _own_docs(user, document_ids)
            missing = REQUIRED_DOCS[person.person_type] - {d.kind for d in docs}
            if missing:
                raise DomainError("MISSING_DOCUMENTS", "مدارک لازم کامل نیست: " + "، ".join(sorted(missing)), 400)
            ch = LivenessChallenge.objects.select_for_update().filter(
                id=liveness_id, user=user, used_at__isnull=True, expires_at__gt=now).first()
            if ch is None:
                raise DomainError("LIVENESS_INVALID", "کد تأیید چهره نامعتبر یا منقضی است؛ کد جدید بگیرید.", 400)
            ch.used_at = now
            ch.save(update_fields=["used_at"])
            req = VerificationRequest.objects.create(person=person, liveness_challenge=ch, submitted_at=now)
            req.documents.set(docs)
            transition(person, "PENDING_VERIFICATION", allowed=PERSON_TRANSITIONS, reason="ثبت درخواست احراز هویت",
                       actor_id=user.id, entity_type="person", decision_ref=f"vr:{req.id}", field="verification_status",
                       ip=ip, correlation_id=correlation_id)
            person.save(update_fields=["verification_status", "updated_at"])
            audit.record("verification.submitted", actor_id=user.id, entity_type="verification", entity_id=req.id, ip=ip, correlation_id=correlation_id)
    except IntegrityError:
        raise DomainError("REQUEST_ALREADY_OPEN", "یک درخواست باز دارید.", 409)
    return req


def owner_request(user, request_id):
    req = VerificationRequest.objects.select_related("person").filter(id=request_id, person__user=user).first()
    if req is None:
        raise NOT_FOUND
    return req


def supplement(user, request_id, document_ids, note="", *, ip=None, correlation_id=""):
    with transaction.atomic():
        req = VerificationRequest.objects.select_for_update().select_related("person").filter(id=request_id, person__user=user).first()
        if req is None:
            raise NOT_FOUND
        if req.status != VStatus.NEEDS_MORE_INFO:
            raise DomainError("NOT_ALLOWED", "این درخواست در انتظار تکمیل مدارک نیست.", 409)
        docs = _own_docs(user, document_ids)
        req.documents.add(*docs)
        reason = (note or "").strip() or "تکمیل مدارک توسط کاربر"
        ref = f"vr:{req.id}"
        transition(req, "PENDING_VERIFICATION", allowed=REQUEST_TRANSITIONS, reason=reason, actor_id=user.id,
                   entity_type="verification", decision_ref=ref, ip=ip, correlation_id=correlation_id)
        transition(req.person, "PENDING_VERIFICATION", allowed=PERSON_TRANSITIONS, reason=reason, actor_id=user.id,
                   entity_type="person", decision_ref=ref, field="verification_status", ip=ip, correlation_id=correlation_id)
        req.save(update_fields=["status", "updated_at"])
        req.person.save(update_fields=["verification_status", "updated_at"])
    return req


def claim(reviewer, request_id, *, ip=None, correlation_id=""):
    with transaction.atomic():
        req = VerificationRequest.objects.select_for_update().select_related("person").filter(id=request_id).first()
        if req is None:
            raise NOT_FOUND
        if req.person.user_id == reviewer.id:
            raise DomainError("SELF_REVIEW_FORBIDDEN", "بررسی درخواست خودتان مجاز نیست.", 403)
        if req.status != VStatus.PENDING_VERIFICATION or (req.assigned_reviewer_id not in (None, reviewer.id)):
            raise DomainError("NOT_CLAIMABLE", "این درخواست قابل برداشت نیست.", 409)
        req.assigned_reviewer = reviewer
        req.save(update_fields=["assigned_reviewer", "updated_at"])
        audit.record("verification.claimed", actor_id=reviewer.id, entity_type="verification", entity_id=req.id, ip=ip, correlation_id=correlation_id)
    return req


def _assigned_request(reviewer, request_id, *, lock=False):
    qs = VerificationRequest.objects.select_related("person", "liveness_challenge")
    if lock:
        qs = qs.select_for_update(of=("self",))
    req = qs.filter(id=request_id).first()
    if req is None:
        raise NOT_FOUND
    if req.assigned_reviewer_id != reviewer.id:
        raise DomainError("NOT_ASSIGNED", "این درخواست به شما ارجاع نشده است.", 403)
    return req


def review_detail(reviewer, request_id, *, ip=None, correlation_id=""):
    req = _assigned_request(reviewer, request_id)
    identity = read_identity(req.person)
    audit.record("identity.private.viewed", actor_id=reviewer.id, entity_type="verification", entity_id=req.id, ip=ip,
                 correlation_id=correlation_id, metadata={"fields": sorted(identity.keys())})
    return req, identity


def decide(reviewer, request_id, decision, reason, *, ip=None, correlation_id=""):
    if decision not in DECISIONS:
        raise DomainError("INVALID_DECISION", "تصمیم نامعتبر است.", 400)
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "دلیل تصمیم (حداقل ۱۰ نویسه) الزامی است.", 400)
    target = DECISIONS[decision]
    now = timezone.now()
    with transaction.atomic():
        req = _assigned_request(reviewer, request_id, lock=True)
        person = Person.objects.select_for_update().get(pk=req.person_id)
        if req.status != VStatus.PENDING_VERIFICATION:
            raise DomainError("NOT_ALLOWED", "این درخواست در وضعیت قابل تصمیم‌گیری نیست.", 409)
        ref = f"vr:{req.id}"
        transition(req, target, allowed=REQUEST_TRANSITIONS, reason=reason, actor_id=reviewer.id, entity_type="verification",
                   decision_ref=ref, ip=ip, correlation_id=correlation_id)
        transition(person, target, allowed=PERSON_TRANSITIONS, reason=reason, actor_id=reviewer.id, entity_type="person",
                   decision_ref=ref, field="verification_status", ip=ip, correlation_id=correlation_id)
        req.decision_at, req.decision_reason = now, reason.strip()
        req.save(update_fields=["status", "decision_at", "decision_reason", "updated_at"])
        if target == VStatus.VERIFIED:
            person.verified_at = now
        person.save(update_fields=["verification_status", "verified_at", "updated_at"])
        notify([person.user_id], "VERIFICATION_DECIDED", {"request_id": str(req.id), "status": target})
        if settings.DOCUMENT_RETENTION_DAYS and target in (VStatus.VERIFIED, VStatus.REJECTED):
            req.documents.update(retention_until=now + timedelta(days=settings.DOCUMENT_RETENTION_DAYS))
    return req


def reviewer_document(reviewer, document_id, *, ip=None, correlation_id=""):
    doc = Document.objects.filter(id=document_id, deleted_at__isnull=True,
                                  verification_requests__assigned_reviewer=reviewer).first()
    if doc is None:
        raise NOT_FOUND
    data = read_document_bytes(doc)
    audit.record("document.viewed", actor_id=reviewer.id, entity_type="document", entity_id=doc.id, ip=ip, correlation_id=correlation_id)
    return doc, data
