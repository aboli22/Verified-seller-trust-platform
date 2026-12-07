from django.utils import timezone

from .models import Notification


def notify(user_ids, code, params=None):
    ids = {i for i in user_ids if i}
    if ids:
        Notification.objects.bulk_create([Notification(user_id=i, type=code, params=params or {}) for i in ids])


def business_user_ids(business, *, manage=True):
    from apps.business.models import BusinessMember, MemberRole

    qs = BusinessMember.objects.filter(business_id=getattr(business, "pk", business), membership_status="ACTIVE")
    if manage:
        qs = qs.filter(member_role__in=(MemberRole.OWNER, MemberRole.MANAGER))
    return list(qs.values_list("person__user_id", flat=True))


def notify_business(business, code, params=None):
    notify(business_user_ids(business), code, params)


def mark_read(user, notification_id):
    return Notification.objects.filter(user=user, id=notification_id, read_at__isnull=True).update(read_at=timezone.now())


def mark_all_read(user):
    return Notification.objects.filter(user=user, read_at__isnull=True).update(read_at=timezone.now())
