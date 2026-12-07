import socket
import struct
import threading
import unittest

from apps.identity.clamd import ScannerError, instream_scan


class FakeClamd:
    """نمونه ساده clamd: دستور zINSTREAM را می‌خواند و بر اساس محتوا پاسخ می‌دهد."""

    def __init__(self, mode="normal"):
        self.mode, self.received = mode, b""
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _read(self, conn, n):
        buf = b""
        while len(buf) < n:
            part = conn.recv(n - len(buf))
            if not part:
                raise EOFError
            buf += part
        return buf

    def _serve(self):
        conn, _ = self.srv.accept()
        with conn:
            assert self._read(conn, 10) == b"zINSTREAM\0"
            data = b""
            while True:
                (size,) = struct.unpack(">I", self._read(conn, 4))
                if size == 0:
                    break
                data += self._read(conn, size)
            self.received = data
            if self.mode == "error":
                conn.sendall(b"INSTREAM size limit exceeded. ERROR\0")
            elif self.mode == "silent":
                return
            elif b"EICAR" in data:
                conn.sendall(b"stream: Eicar-Test-Signature FOUND\0")
            else:
                conn.sendall(b"stream: OK\0")
        self.srv.close()

    def client(self):
        return socket.create_connection(("127.0.0.1", self.port), timeout=5)


class InstreamTests(unittest.TestCase):
    def test_clean_file_and_chunking(self):
        fake = FakeClamd()
        data = b"x" * 200_000  # چند تکه (۶۵۵۳۶ بایتی)
        with fake.client() as c:
            self.assertTrue(instream_scan(c, data))
        self.assertEqual(fake.received, data)

    def test_infected_file(self):
        fake = FakeClamd()
        with fake.client() as c:
            self.assertFalse(instream_scan(c, b"abc EICAR-TEST def"))

    def test_error_and_empty_answers_fail_closed(self):
        for mode in ("error", "silent"):
            fake = FakeClamd(mode)
            with fake.client() as c, self.assertRaises(ScannerError):
                instream_scan(c, b"data")

    def test_empty_payload(self):
        fake = FakeClamd()
        with fake.client() as c:
            self.assertTrue(instream_scan(c, b""))


if __name__ == "__main__":
    unittest.main()
