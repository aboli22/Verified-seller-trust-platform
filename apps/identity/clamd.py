"""پروتکل INSTREAM سرویس clamd (ClamAV). بدون وابستگی به Django تا مستقل قابل آزمون باشد."""
import struct


class ScannerError(Exception):
    """اسکنر در دسترس نیست یا پاسخ نامعتبر داد. فراخوان باید *رد کردن فایل* را در پیش بگیرد (fail-closed)."""


def instream_scan(sock, data: bytes, chunk: int = 65536) -> bool:
    """True = پاک، False = بدافزار پیدا شد. هر پاسخ دیگر ScannerError است."""
    sock.sendall(b"zINSTREAM\0")
    for i in range(0, len(data), chunk):
        part = data[i:i + chunk]
        sock.sendall(struct.pack(">I", len(part)) + part)
    sock.sendall(struct.pack(">I", 0))
    resp = b""
    while not resp.endswith(b"\0") and len(resp) < 4096:
        buf = sock.recv(4096)
        if not buf:
            break
        resp += buf
    text = resp.rstrip(b"\0\n").decode("utf-8", "replace")
    if text.endswith("OK"):
        return True
    if text.endswith("FOUND"):
        return False
    raise ScannerError(text or "empty response")
