import secrets
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit import services as audit
from apps.business.models import Business
from apps.business.services import member_business
from apps.core.exceptions import DomainError
from apps.notifications.services import notify_business
from apps.identity.models import Person
from apps.workflow.models import StatusHistory
from apps.workflow.services import transition

from . import dnscheck
from .handles import canonical_url, normalize_handle
from .models import (ChallengeMethod, ChallengeState, DigitalAccount, DigitalAccountChallenge, DisputeStatus,
                     OwnershipDispute, OwnershipStatus as OS)

NOT_FOUND = DomainError("NOT_FOUND", "یافت نشد.", 404)
ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
ACCOUNT_TRANSITIONS = {
    OS.UNVERIFIED: (OS.PENDING_REVIEW, OS.VERIFIED, OS.DISPUTED, OS.REVOKED),
    OS.PENDING_REVIEW: (OS.VERIFIED, OS.FAILED, OS.DISPUTED, OS.REVOKED),
    OS.FAILED: (OS.UNVERIFIED, OS.REVOKED),
    OS.VERIFIED: (OS.EXPIRED, OS.REVOKED),
    OS.EXPIRED: (OS.UNVERIFIED, OS.REVOKED),
    OS.DISPUTED: (OS.VERIFIED, OS.FAILED, OS.REVOKED),
    OS.REVOKED: (OS.UNVERIFIED, OS.DISPUTED),
}


def _move(acc, to, reason, actor_id, ctx, **fields):
    transition(acc, to, allowed=ACCOUNT_TRANSITIONS, reason=reason, actor_id=actor_id, entity_type="digital_account",
               field="ownership_status", **ctx)
    for key, value in fields.items():
        setattr(acc, key, value)
    acc.save()


def _initial_history(acc, status, reason, actor_id, ctx):
    StatusHistory.objects.create(entity_type="digital_account", entity_id=str(acc.id), from_status="", to_status=status,
                                 reason=reason, actor_id=actor_id)
    audit.record("digital_account.status_changed", actor_id=actor_id, entity_type="digital_account", entity_id=acc.id,
                 ip=ctx.get("ip"), correlation_id=ctx.get("correlation_id", ""), metadata={"from": "", "to": status})


def _verified_holder(platform, handle, exclude_business):
    """دارنده فعلی «تأییدشده» صفحه (قفل‌شده). اگر مهلتش گذشته باشد همین‌جا منقضی می‌شود."""
    holder = (DigitalAccount.objects.select_for_update()
              .filter(platform=platform, handle=handle, ownership_status=OS.VERIFIED)
              .exclude(business=exclude_business).first())
    if holder and holder.expires_at and holder.expires_at <= timezone.now():
        _move(holder, OS.EXPIRED, "انقضای مهلت اعتبار تأیید", None, {})
        return None
    return holder


def _locked_account(user, account_id, *, manage=True):
    acc = DigitalAccount.objects.select_for_update(of=("self",)).select_related("business").filter(id=account_id).first()
    if acc is None:
        raise NOT_FOUND
    member_business(user, acc.business_id, manage=manage)
    return acc


def _become_verified(acc, via, actor_id, ctx):
    now = timezone.now()
    _move(acc, OS.VERIFIED, f"اثبات مالکیت صفحه ({via})", actor_id, ctx, verification_method=via, verified_at=now,
          last_checked_at=now, expires_at=now + timedelta(days=settings.ACCOUNT_VERIFICATION_TTL_DAYS))


# ---------- ثبت و مدیریت حساب ----------
def add_account(user, business_id, platform, raw_handle, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    biz = member_business(user, business_id, manage=True)
    try:
        handle = normalize_handle(platform, raw_handle)
    except ValueError:
        raise DomainError("INVALID_HANDLE", "شناسه یا نشانی صفحه معتبر نیست.", 400)
    try:
        with transaction.atomic():
            active = DigitalAccount.objects.filter(business=biz).exclude(ownership_status=OS.REVOKED).count()
            if active >= settings.MAX_ACCOUNTS_PER_BUSINESS:
                raise DomainError("QUOTA_EXCEEDED", "سقف تعداد حساب‌ها پر شده است.", 409)
            own = DigitalAccount.objects.select_for_update().filter(business=biz, platform=platform, handle=handle).first()
            if own and own.ownership_status != OS.REVOKED:
                raise DomainError("ACCOUNT_EXISTS", "این صفحه قبلاً ثبت شده است.", 409)
            holder = _verified_holder(platform, handle, biz)
            if own:
                target = OS.DISPUTED if holder else OS.UNVERIFIED
                _move(own, target, "ثبت مجدد توسط مالک", user.id, ctx)
                acc = own
            else:
                status = OS.DISPUTED if holder else OS.UNVERIFIED
                acc = DigitalAccount.objects.create(business=biz, platform=platform, handle=handle, ownership_status=status)
                _initial_history(acc, status, "ثبت صفحه توسط مالک", user.id, ctx)
            if holder:
                OwnershipDispute.objects.create(claimant_account=acc, existing_account=holder)
                notify_business(holder.business_id, "DISPUTE_OPENED", {"platform": platform, "handle": handle})
                audit.record("digital_account.dispute_opened", actor_id=user.id, entity_type="digital_account", entity_id=acc.id, **ctx)
            audit.record("digital_account.added", actor_id=user.id, entity_type="digital_account", entity_id=acc.id, **ctx,
                         metadata={"platform": platform})
    except IntegrityError:
        raise DomainError("ACCOUNT_EXISTS", "این صفحه قبلاً ثبت شده است.", 409)
    return acc


def list_accounts(user, business_id):
    biz = member_business(user, business_id)
    return list(DigitalAccount.objects.filter(business=biz).prefetch_related("challenges").order_by("created_at"))


def account_view(acc):
    latest = max(acc.challenges.all(), key=lambda c: c.created_at, default=None)
    data = {"id": str(acc.id), "platform": acc.platform, "handle": acc.handle, "url": canonical_url(acc.platform, acc.handle),
            "ownership_status": acc.ownership_status, "verification_method": acc.verification_method,
            "verified_at": acc.verified_at, "expires_at": acc.expires_at, "public_link_token": acc.public_token}
    if latest:
        data["last_challenge"] = {"method": latest.method, "state": latest.state, "expires_at": latest.expires_at,
                                  "note": latest.decision_note if latest.state == ChallengeState.FAILED else ""}
    return data


def instructions_for(ch, acc):
    if ch.method == ChallengeMethod.DNS_TXT:
        return {"record_type": "TXT", "record_name": f"_dcitp-verify.{acc.handle}", "record_value": ch.token,
                "text": "این رکورد TXT را در تنظیمات DNS دامنه اضافه کنید و سپس «بررسی» را بزنید. انتشار DNS ممکن است کمی طول بکشد."}
    return {"code": ch.token,
            "text": f"کد {ch.token} را در بخش بیو یا توضیحات صفحه قرار دهید و «بررسی» را بزنید. کارشناس وجود کد را بررسی می‌کند. "
                    "پس از تأیید، کد را حذف و لینک گواهی را جایگزین کنید."}


def start_verification(user, account_id, method, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    now = timezone.now()
    with transaction.atomic():
        acc = _locked_account(user, account_id)
        expected = ChallengeMethod.DNS_TXT if acc.platform == "WEBSITE" else ChallengeMethod.BIO_CODE
        if method != expected:
            raise DomainError("METHOD_NOT_SUPPORTED", "این روش تأیید برای این پلتفرم پشتیبانی نمی‌شود.", 400)
        if acc.ownership_status not in (OS.UNVERIFIED, OS.FAILED, OS.EXPIRED, OS.DISPUTED):
            raise DomainError("NOT_ALLOWED", "در وضعیت فعلی امکان شروع تأیید نیست.", 409)
        if acc.challenges.filter(created_at__gte=now - timedelta(days=1)).count() >= settings.CHALLENGE_MAX_PER_DAY:
            raise DomainError("RATE_LIMITED", "تعداد درخواست تأیید امروز بیش از حد مجاز است.", 429)
        if acc.ownership_status in (OS.FAILED, OS.EXPIRED):
            _move(acc, OS.UNVERIFIED, "شروع تأیید مجدد", user.id, ctx)
        acc.challenges.filter(state__in=[ChallengeState.ISSUED, ChallengeState.SUBMITTED]).update(state=ChallengeState.EXPIRED)
        token = "DCITP-" + "".join(secrets.choice(ALPHABET) for _ in range(12))
        ch = DigitalAccountChallenge.objects.create(account=acc, method=method, token=token, created_at=now,
                                                    expires_at=now + timedelta(hours=settings.CHALLENGE_TTL_HOURS))
        audit.record("digital_account.challenge_issued", actor_id=user.id, entity_type="digital_account", entity_id=acc.id,
                     metadata={"method": method}, **ctx)
    return ch, acc


def check_verification(user, account_id, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    now = timezone.now()
    # فاز 1: خواندن بدون قفل و بدون نگه‌داشتن تراکنش حین درخواست شبکه
    acc0 = DigitalAccount.objects.select_related("business").filter(id=account_id).first()
    if acc0 is None:
        raise NOT_FOUND
    member_business(user, acc0.business_id, manage=True)
    ch0 = acc0.challenges.filter(state=ChallengeState.ISSUED).order_by("-created_at").first()
    if ch0 is None or ch0.expires_at <= now:
        raise DomainError("NO_ACTIVE_CHALLENGE", "درخواست تأیید فعالی وجود ندارد؛ از نو شروع کنید.", 409)
    found = None
    if ch0.method == ChallengeMethod.DNS_TXT:
        values = dnscheck.lookup_txt(f"_dcitp-verify.{acc0.handle}")
        found = ch0.token in [v.strip() for v in values]

    # فاز 2: اعمال نتیجه با قفل
    with transaction.atomic():
        acc = _locked_account(user, account_id)
        ch = acc.challenges.select_for_update().filter(id=ch0.id, state=ChallengeState.ISSUED).first()
        if ch is None:
            raise DomainError("NO_ACTIVE_CHALLENGE", "درخواست تأیید فعالی وجود ندارد.", 409)
        ch.checks += 1
        if ch.checks > settings.CHALLENGE_MAX_CHECKS:
            ch.state = ChallengeState.FAILED
            ch.save()
            return {"result": "TOO_MANY_CHECKS"}
        if ch.method == ChallengeMethod.DNS_TXT:
            if not found:
                ch.save()
                acc.last_checked_at = now
                acc.save(update_fields=["last_checked_at", "updated_at"])
                return {"result": "NOT_FOUND"}
            ch.state, ch.decided_at = ChallengeState.PASSED, now
            ch.save()
            return {"result": _proof_passed(acc, user.id, ch.method, ctx)}
        ch.state, ch.submitted_at = ChallengeState.SUBMITTED, now
        ch.save()
        if acc.ownership_status == OS.UNVERIFIED:
            _move(acc, OS.PENDING_REVIEW, "ارسال برای بررسی کارشناس", user.id, ctx, last_checked_at=now)
        return {"result": "PENDING_REVIEW"}


def _proof_passed(acc, actor_id, via, ctx):
    """اثبات کنترل صفحه موفق بود. اگر صفحه برای دیگری تأیید شده باشد، تأیید فوری نمی‌شود و اختلاف باز می‌شود."""
    if acc.ownership_status == OS.DISPUTED:
        dispute = OwnershipDispute.objects.select_for_update().filter(claimant_account=acc, status=DisputeStatus.OPEN).first()
        if dispute:
            dispute.claimant_proof_passed = True
            dispute.save(update_fields=["claimant_proof_passed"])
        acc.verification_method = via
        acc.save(update_fields=["verification_method", "updated_at"])
        audit.record("digital_account.dispute_proof_passed", actor_id=actor_id, entity_type="digital_account", entity_id=acc.id, **ctx)
        return "DISPUTE_PENDING"
    holder = _verified_holder(acc.platform, acc.handle, acc.business)
    if holder is None:
        try:
            with transaction.atomic():
                _become_verified(acc, via, actor_id, ctx)
            return "VERIFIED"
        except IntegrityError:  # هم‌زمانی: دیگری لحظه‌ای قبل تأیید شد
            acc.refresh_from_db()
            holder = _verified_holder(acc.platform, acc.handle, acc.business)
            if holder is None:
                raise
    _move(acc, OS.DISPUTED, "اثبات کنترل صفحه‌ای که برای کسب‌وکار دیگری تأیید شده است", actor_id, ctx, verification_method=via)
    OwnershipDispute.objects.create(claimant_account=acc, existing_account=holder, claimant_proof_passed=True)
    notify_business(holder.business_id, "DISPUTE_OPENED", {"platform": acc.platform, "handle": acc.handle})
    audit.record("digital_account.dispute_opened", actor_id=actor_id, entity_type="digital_account", entity_id=acc.id, **ctx)
    return "DISPUTE_PENDING"


def remove_account(user, account_id, reason="", *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    with transaction.atomic():
        acc = _locked_account(user, account_id)
        if acc.ownership_status == OS.REVOKED:
            raise DomainError("NOT_ALLOWED", "این صفحه قبلاً حذف شده است.", 409)
        _move(acc, OS.REVOKED, (reason or "").strip() or "حذف توسط مالک", user.id, ctx)
        OwnershipDispute.objects.filter(claimant_account=acc, status=DisputeStatus.OPEN).update(
            status=DisputeStatus.DECIDED, decision="WITHDRAWN", decided_at=timezone.now())
    return acc


# ---------- بررسی کارشناس برای کد بیو ----------
def _is_owner(reviewer, business):
    return Person.objects.filter(pk=business.owner_person_id, user=reviewer).exists()


def review_channel_check(reviewer, challenge_id, decision, reason, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    if decision not in ("CONFIRM", "REJECT"):
        raise DomainError("INVALID_DECISION", "تصمیم نامعتبر است.", 400)
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "دلیل تصمیم (حداقل ۱۰ نویسه) الزامی است.", 400)
    now = timezone.now()
    with transaction.atomic():
        ch = (DigitalAccountChallenge.objects.select_for_update(of=("self",)).select_related("account__business")
              .filter(id=challenge_id).first())
        if ch is None:
            raise NOT_FOUND
        if ch.state != ChallengeState.SUBMITTED:
            raise DomainError("NOT_ALLOWED", "این مورد در انتظار بررسی نیست.", 409)
        if _is_owner(reviewer, ch.account.business):
            raise DomainError("SELF_REVIEW_FORBIDDEN", "بررسی صفحه کسب‌وکار خودتان مجاز نیست.", 403)
        acc = DigitalAccount.objects.select_for_update().get(pk=ch.account_id)
        ch.decided_at, ch.decided_by, ch.decision_note = now, reviewer, reason.strip()
        if decision == "CONFIRM":
            ch.state = ChallengeState.PASSED
            ch.save()
            outcome = _proof_passed(acc, reviewer.id, ch.method, ctx)
        else:
            ch.state = ChallengeState.FAILED
            ch.save()
            if acc.ownership_status == OS.PENDING_REVIEW:
                _move(acc, OS.FAILED, "عدم مشاهده کد تأیید در صفحه", reviewer.id, ctx)
            outcome = "FAILED"
        notify_business(acc.business_id, "CHANNEL_REVIEWED", {"platform": acc.platform, "handle": acc.handle, "outcome": outcome})
        audit.record("digital_account.check_reviewed", actor_id=reviewer.id, entity_type="digital_account", entity_id=acc.id,
                     metadata={"decision": decision, "outcome": outcome}, **ctx)
    return outcome


def check_queue(reviewer):
    rows = (DigitalAccountChallenge.objects.filter(state=ChallengeState.SUBMITTED)
            .select_related("account__business").order_by("submitted_at")[:100])
    return [r for r in rows if not _is_owner(reviewer, r.account.business)]


# ---------- اختلاف مالکیت ----------
def _my_business_ids(user):
    person = Person.objects.filter(user=user).first()
    if not person:
        return []
    return list(Business.objects.filter(members__person=person, members__membership_status="ACTIVE").values_list("id", flat=True))


def _party_role(user, dispute):
    ids = _my_business_ids(user)
    if dispute.claimant_account.business_id in ids:
        return "CLAIMANT"
    if dispute.existing_account.business_id in ids:
        return "EXISTING"
    return None


def list_disputes(user):
    ids = _my_business_ids(user)
    qs = (OwnershipDispute.objects.select_related("claimant_account", "existing_account")
          .filter(Q(claimant_account__business_id__in=ids) | Q(existing_account__business_id__in=ids)))
    return list(qs.order_by("-opened_at")[:100])


def dispute_for_party(user, dispute_id):
    d = OwnershipDispute.objects.select_related("claimant_account", "existing_account").filter(id=dispute_id).first()
    role = _party_role(user, d) if d else None
    if role is None:
        raise NOT_FOUND
    return d, role


def dispute_party_view(d, role):
    done = d.status == DisputeStatus.DECIDED
    return {"id": str(d.id), "my_role": role, "platform": d.claimant_account.platform, "handle": d.claimant_account.handle,
            "status": d.status, "claimant_proof_passed": d.claimant_proof_passed, "existing_response": d.existing_response,
            "decision": d.decision if done else "", "decision_reason": d.decision_reason if done else "", "opened_at": d.opened_at}


def respond_dispute(user, dispute_id, text, *, ip=None, correlation_id=""):
    with transaction.atomic():
        d, role = dispute_for_party(user, dispute_id)
        if role != "EXISTING":
            raise DomainError("FORBIDDEN", "فقط دارنده فعلی تأیید می‌تواند پاسخ دهد.", 403)
        member_business(user, d.existing_account.business_id, manage=True)
        d = OwnershipDispute.objects.select_for_update().get(pk=d.pk)
        if d.status != DisputeStatus.OPEN:
            raise DomainError("NOT_ALLOWED", "این اختلاف بسته شده است.", 409)
        d.existing_response, d.responded_at = text.strip(), timezone.now()
        d.save(update_fields=["existing_response", "responded_at"])
        audit.record("ownership_dispute.responded", actor_id=user.id, entity_type="ownership_dispute", entity_id=d.id,
                     ip=ip, correlation_id=correlation_id)
    return d


def decide_dispute(reviewer, dispute_id, decision, reason, *, ip=None, correlation_id=""):
    ctx = {"ip": ip, "correlation_id": correlation_id}
    if decision not in ("CLAIMANT_WINS", "EXISTING_WINS"):
        raise DomainError("INVALID_DECISION", "تصمیم نامعتبر است.", 400)
    if len((reason or "").strip()) < 10:
        raise DomainError("REASON_REQUIRED", "دلیل تصمیم (حداقل ۱۰ نویسه) الزامی است.", 400)
    now = timezone.now()
    with transaction.atomic():
        d = OwnershipDispute.objects.select_for_update().filter(id=dispute_id).first()
        if d is None:
            raise NOT_FOUND
        if d.status != DisputeStatus.OPEN:
            raise DomainError("NOT_ALLOWED", "این اختلاف قبلاً تصمیم‌گیری شده است.", 409)
        accounts = {a.id: a for a in DigitalAccount.objects.select_for_update(of=("self",)).select_related("business")
                    .filter(id__in=[d.claimant_account_id, d.existing_account_id]).order_by("id")}
        claimant, existing = accounts[d.claimant_account_id], accounts[d.existing_account_id]
        if _is_owner(reviewer, claimant.business) or _is_owner(reviewer, existing.business):
            raise DomainError("SELF_REVIEW_FORBIDDEN", "رسیدگی به اختلاف کسب‌وکار خودتان مجاز نیست.", 403)
        note = f"نتیجه رسیدگی اختلاف: {reason.strip()}"
        if decision == "CLAIMANT_WINS":
            if not d.claimant_proof_passed or claimant.ownership_status != OS.DISPUTED:
                raise DomainError("PROOF_REQUIRED", "مدعی هنوز کنترل صفحه را اثبات نکرده است.", 409)
            if existing.ownership_status == OS.VERIFIED:
                _move(existing, OS.REVOKED, note, reviewer.id, ctx)
            _become_verified(claimant, claimant.verification_method or "BIO_CODE", reviewer.id, ctx)
        else:
            _move(claimant, OS.FAILED, note, reviewer.id, ctx)
        d.status, d.decision, d.decision_reason = DisputeStatus.DECIDED, decision, reason.strip()
        d.decided_by, d.decided_at = reviewer, now
        d.save()
        for biz_id in (claimant.business_id, existing.business_id):
            notify_business(biz_id, "DISPUTE_DECIDED", {"platform": claimant.platform, "handle": claimant.handle, "outcome": decision})
        audit.record("ownership_dispute.decided", actor_id=reviewer.id, entity_type="ownership_dispute", entity_id=d.id,
                     metadata={"decision": decision}, **ctx)
    return d


def open_disputes():
    return list(OwnershipDispute.objects.filter(status=DisputeStatus.OPEN)
                .select_related("claimant_account__business__owner_person", "existing_account__business__owner_person")
                .order_by("opened_at")[:100])


def get_dispute(dispute_id):
    d = (OwnershipDispute.objects.select_related("claimant_account__business__owner_person", "existing_account__business__owner_person")
         .filter(id=dispute_id).first())
    if d is None:
        raise NOT_FOUND
    return d


def expire_due_accounts():
    now = timezone.now()
    count = 0
    for acc in DigitalAccount.objects.filter(ownership_status=OS.VERIFIED, expires_at__lte=now):
        with transaction.atomic():
            locked = DigitalAccount.objects.select_for_update().get(pk=acc.pk)
            if locked.ownership_status == OS.VERIFIED and locked.expires_at <= now:
                _move(locked, OS.EXPIRED, "انقضای مهلت اعتبار تأیید", None, {})
                count += 1
    return count
