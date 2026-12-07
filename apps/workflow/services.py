from apps.audit import services as audit
from apps.core.exceptions import DomainError

from .models import StatusHistory


def transition(obj, to_status, *, allowed, reason, actor_id, entity_type, decision_ref="", field="status", ip=None, correlation_id=""):
    """تغییر وضعیت با قاعده: فقط گذارهای مجاز، دلیل اجباری، ثبت تاریخچه و ممیزی. فراخوان باید obj را قفل کرده باشد."""
    current = getattr(obj, field)
    if to_status not in allowed.get(current, ()):
        raise DomainError("INVALID_TRANSITION", "این تغییر وضعیت مجاز نیست.", 409)
    if not (reason or "").strip():
        raise DomainError("REASON_REQUIRED", "ثبت دلیل الزامی است.", 400)
    setattr(obj, field, to_status)
    StatusHistory.objects.create(
        entity_type=entity_type, entity_id=str(obj.pk), from_status=current, to_status=to_status,
        reason=reason.strip(), actor_id=actor_id, decision_ref=decision_ref,
    )
    audit.record(f"{entity_type}.status_changed", actor_id=actor_id, entity_type=entity_type, entity_id=obj.pk, ip=ip,
                 correlation_id=correlation_id, metadata={"from": current, "to": to_status, "decision_ref": decision_ref})
