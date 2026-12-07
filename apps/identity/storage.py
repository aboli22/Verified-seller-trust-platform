import os
import re
import tempfile

from django.conf import settings

_KEY_RE = re.compile(r"^[0-9a-f]{64}\.bin$")


class LocalPrivateStorage:
    """ذخیره‌سازی روی دیسک خصوصی (خارج از مسیر وب). فایل‌ها قبل از رسیدن به اینجا رمزنگاری شده‌اند.
    برای تولید با چند سرور، یک آداپتر S3-سازگار با همین رابط جایگزین شود."""

    def __init__(self):
        self.root = os.path.abspath(settings.DOCUMENT_STORAGE_ROOT)
        os.makedirs(self.root, mode=0o700, exist_ok=True)

    def _path(self, key):
        if not _KEY_RE.match(key):
            raise ValueError("invalid storage key")
        return os.path.join(self.root, key[:2], key)

    def save(self, key, data: bytes):
        path = self._path(key)
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def delete(self, key):
        try:
            os.unlink(self._path(key))
        except FileNotFoundError:
            pass

    def read(self, key) -> bytes:
        with open(self._path(key), "rb") as f:
            return f.read()
