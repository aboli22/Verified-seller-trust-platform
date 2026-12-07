"""ارسال پیامک از طریق درگاه HTTP قابل‌پیکربندی (بدون وابستگی به Django تا مستقل قابل آزمون باشد).
قالب بدنه یک JSON است که جانشین‌های {phone} (+98912…)، {phone_local} (0912…) و {phone_intl} (98912…) و {message} در مقدارهای آن
جایگزین می‌شوند. پیام و شماره هرگز در متن خطا یا لاگ نمی‌آیند (پیام شامل کد ورود است)."""
import json
import urllib.error
import urllib.parse
import urllib.request


class SmsGatewayError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # تغییر مسیر دنبال نمی‌شود (جلوگیری از ارسال کد به مقصد دیگر)


def _fill(value, mapping):
    if isinstance(value, str):
        for key, val in mapping.items():
            value = value.replace("{" + key + "}", val)
        return value
    if isinstance(value, dict):
        return {k: _fill(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill(v, mapping) for v in value]
    return value


def send_http(*, url, phone, message, method="POST", headers=None, body_template=None, encoding="json",
              timeout=10, allow_insecure=False, success_contains=""):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" and not allow_insecure:
        raise SmsGatewayError("درگاه پیامک باید https باشد.")
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise SmsGatewayError("نشانی درگاه پیامک نامعتبر است.")
    digits = phone.lstrip("+")
    mapping = {"phone": phone, "phone_local": "0" + digits[2:] if digits.startswith("98") else digits, "phone_intl": digits, "message": message}
    payload = _fill(body_template or {}, mapping)
    hdrs = {k: str(v) for k, v in (headers or {}).items()}
    data = None
    target = url
    method = method.upper()
    if method == "GET":
        sep = "&" if parsed.query else "?"
        target = url + sep + urllib.parse.urlencode(payload)
    elif encoding == "form":
        data = urllib.parse.urlencode(payload).encode()
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    else:
        data = json.dumps(payload, ensure_ascii=False).encode()
        hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
    req = urllib.request.Request(target, data=data, headers=hdrs, method=method)
    # system/VPN proxy settings must not intercept SMS traffic (it carries login codes)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as resp:
            status, body = resp.status, resp.read(65536).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise SmsGatewayError(f"درگاه پیامک با وضعیت {exc.code} پاسخ داد.") from None
    except (urllib.error.URLError, OSError) as exc:
        raise SmsGatewayError(f"اتصال به درگاه پیامک ناموفق بود ({type(exc).__name__}).") from None
    if not 200 <= status < 300:
        raise SmsGatewayError(f"درگاه پیامک با وضعیت {status} پاسخ داد.")
    if success_contains and success_contains not in body:
        raise SmsGatewayError("پاسخ درگاه پیامک نشانه موفقیت نداشت.")
