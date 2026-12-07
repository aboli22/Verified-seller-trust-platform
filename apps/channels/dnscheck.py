"""بررسی رکورد TXT دامنه. فقط پرس‌وجوی DNS است (هیچ درخواست HTTP به مقصد دلخواه کاربر ارسال نمی‌شود، پس SSRF ندارد)."""


def lookup_txt(name: str) -> list:
    import dns.exception
    import dns.resolver

    resolver = dns.resolver.Resolver()
    resolver.lifetime = 4
    resolver.timeout = 3
    try:
        answers = resolver.resolve(name, "TXT")
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers, dns.exception.Timeout):
        return []
    return ["".join(part.decode("utf-8", "ignore") for part in rr.strings) for rr in answers]
