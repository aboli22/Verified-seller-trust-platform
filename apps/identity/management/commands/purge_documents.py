from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.complaints.models import ComplaintEvidence
from apps.identity.models import Document
from apps.identity.storage import LocalPrivateStorage


class Command(BaseCommand):
    help = ("فایل مدارکی را که مهلت نگهداری‌شان (retention_until) گذشته حذف می‌کند و رکورد را با deleted_at نگه می‌دارد (هش و فراداده برای ممیزی). "
            "مدارک درخواست‌های باز و مستندات پرونده‌های بسته‌نشده حذف نمی‌شوند. با cron روزانه اجرا شود. نسخه‌های پشتیبان تا پایان چرخه نگهداری خودشان باقی می‌مانند.")

    def handle(self, *args, **options):
        now = timezone.now()
        storage = LocalPrivateStorage()
        purged = skipped = 0
        for doc in Document.objects.filter(retention_until__lte=now, deleted_at__isnull=True).iterator():
            in_open_request = doc.verification_requests.filter(status__in=["PENDING_VERIFICATION", "NEEDS_MORE_INFO"]).exists()
            in_open_case = ComplaintEvidence.objects.filter(document=doc).exclude(complaint__status="CLOSED").exists()
            if in_open_request or in_open_case:
                skipped += 1
                continue
            with transaction.atomic():
                storage.delete(doc.storage_key)
                Document.objects.filter(pk=doc.pk).update(deleted_at=now)
                audit.record("document.purged", entity_type="document", entity_id=doc.id, metadata={"kind": doc.kind})
            purged += 1
        self.stdout.write(f"{purged} مدرک حذف شد، {skipped} مورد به‌دلیل پرونده یا درخواست باز نگه داشته شد.")
