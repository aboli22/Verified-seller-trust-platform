import socket

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from .clamd import ScannerError, instream_scan


class Scanner:
    def is_clean(self, data: bytes) -> bool:  # pragma: no cover - interface
        raise NotImplementedError


class NoopScanner(Scanner):
    """فقط توسعه: هیچ اسکنی انجام نمی‌دهد. در تولید باید آداپتر ClamAV یا معادل آن تنظیم شود."""

    def is_clean(self, data):
        return True


class ClamdScanner(Scanner):
    """اسکن با clamd (TCP یا سوکت یونیکس). اگر سرویس در دسترس نباشد ScannerError پرتاب می‌شود و فایل پذیرفته نمی‌شود."""

    def is_clean(self, data):
        timeout = settings.CLAMD_TIMEOUT
        try:
            if settings.CLAMD_SOCKET:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(timeout)
                sock.connect(settings.CLAMD_SOCKET)
            else:
                sock = socket.create_connection((settings.CLAMD_HOST, settings.CLAMD_PORT), timeout=timeout)
            with sock:
                return instream_scan(sock, data)
        except OSError as exc:
            raise ScannerError(f"clamd unreachable: {exc}") from exc


def get_scanner() -> Scanner:
    if not settings.DOCUMENT_SCANNER:
        raise ImproperlyConfigured("DOCUMENT_SCANNER تنظیم نشده است.")
    return import_string(settings.DOCUMENT_SCANNER)()
