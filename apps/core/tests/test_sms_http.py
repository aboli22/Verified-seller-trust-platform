import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from apps.core.sms_http import SmsGatewayError, send_http


def serve(responder):
    seen = []

    class H(BaseHTTPRequestHandler):
        def _do(self):
            length = int(self.headers.get("Content-Length") or 0)
            seen.append({"method": self.command, "path": self.path, "headers": dict(self.headers), "body": self.rfile.read(length).decode()})
            status, headers, body = responder(self.path)
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body.encode())

        do_GET = do_POST = _do

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


class SmsHttpTests(unittest.TestCase):
    def test_json_post_fills_placeholders_and_custom_header(self):
        srv, seen = serve(lambda p: (200, {}, '{"status":"ok"}'))
        send_http(url=f"http://127.0.0.1:{srv.server_port}/send", phone="+989121234567", message="کد: 123456", allow_insecure=True,
                  headers={"X-Api-Key": "secret"}, body_template={"to": "{phone_local}", "text": "{message}", "meta": {"intl": "{phone_intl}", "n": 5}},
                  success_contains='"ok"')
        req = seen[0]
        self.assertEqual(req["method"], "POST")
        self.assertEqual(json.loads(req["body"]), {"to": "09121234567", "text": "کد: 123456", "meta": {"intl": "989121234567", "n": 5}})
        self.assertEqual(req["headers"]["X-Api-Key"], "secret")
        self.assertIn("application/json", req["headers"]["Content-Type"])
        srv.shutdown()

    def test_form_and_get_encodings(self):
        srv, seen = serve(lambda p: (200, {}, "OK"))
        base = f"http://127.0.0.1:{srv.server_port}/s"
        send_http(url=base, phone="+989121234567", message="m 1", allow_insecure=True, encoding="form", body_template={"r": "{phone_intl}", "t": "{message}"})
        self.assertEqual(parse_qs(seen[0]["body"]), {"r": ["989121234567"], "t": ["m 1"]})
        send_http(url=base + "?k=1", method="GET", phone="+989121234567", message="x y", allow_insecure=True, body_template={"to": "{phone}", "t": "{message}"})
        q = parse_qs(urlparse(seen[1]["path"]).query)
        self.assertEqual((seen[1]["method"], q["k"], q["to"], q["t"]), ("GET", ["1"], ["+989121234567"], ["x y"]))
        srv.shutdown()

    def test_failures_are_errors_without_leaking_secrets(self):
        srv, _ = serve(lambda p: (500, {}, "boom"))
        with self.assertRaises(SmsGatewayError) as ctx:
            send_http(url=f"http://127.0.0.1:{srv.server_port}/", phone="+989121234567", message="کد: 654321", allow_insecure=True)
        self.assertNotIn("654321", str(ctx.exception))
        self.assertNotIn("989121234567", str(ctx.exception))
        srv.shutdown()
        srv2, _ = serve(lambda p: (200, {}, "FAILED"))
        with self.assertRaises(SmsGatewayError):
            send_http(url=f"http://127.0.0.1:{srv2.server_port}/", phone="+989121234567", message="m", allow_insecure=True, success_contains="OK")
        srv2.shutdown()

    def test_redirect_is_not_followed(self):
        target, seen_target = serve(lambda p: (200, {}, "OK"))
        srv, _ = serve(lambda p: (302, {"Location": f"http://127.0.0.1:{target.server_port}/stolen"}, ""))
        with self.assertRaises(SmsGatewayError):
            send_http(url=f"http://127.0.0.1:{srv.server_port}/", phone="+989121234567", message="m", allow_insecure=True)
        self.assertEqual(seen_target, [])  # کد به مقصد تغییر مسیر داده‌شده نرسید
        srv.shutdown(); target.shutdown()

    def test_https_required_and_unreachable(self):
        with self.assertRaises(SmsGatewayError):
            send_http(url="http://sms.example.ir/send", phone="+989121234567", message="m")
        with self.assertRaises(SmsGatewayError):
            send_http(url="ftp://x/y", phone="+989121234567", message="m", allow_insecure=True)
        with self.assertRaises(SmsGatewayError):
            send_http(url="http://127.0.0.1:1/", phone="+989121234567", message="m", allow_insecure=True, timeout=2)


if __name__ == "__main__":
    unittest.main()
