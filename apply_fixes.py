r"""Applies the fixes found by the first test run.
Run from the project folder (next to manage.py):  .venv/Scripts/python apply_fixes.py
Safe to run twice. Nothing is deleted: stale files are MOVED into the _stale_backup folder."""
import os
import re
import shutil
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
results = []


def path(rel):
    return os.path.join(ROOT, *rel.split("/"))


def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def write(p, s):
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(s)


def patch(label, rel, fn):
    p = path(rel)
    if not os.path.exists(p):
        results.append((label, "FILE NOT FOUND: " + rel))
        return
    new, status = fn(read(p))
    if status == "applied":
        write(p, new)
    results.append((label, status))


def fix_crypto(s):
    if "def reencrypt_text" in s:
        return s, "already applied"
    if s.count("def blind_index(") != 1:
        return s, "NOT APPLIED (unexpected file content - send me apps/core/crypto.py)"
    add = ("def reencrypt_text(token: str, aad: str) -> str:\n"
           "    return encrypt_text(decrypt_text(token, aad), aad)\n\n\n")
    return s.replace("def blind_index(", add + "def blind_index(", 1), "applied"


def fix_sms_proxy(s):
    if "ProxyHandler({})" in s:
        return s, "already applied"
    old = "opener = urllib.request.build_opener(_NoRedirect)"
    if s.count(old) != 1:
        return s, "NOT APPLIED (unexpected file content - send me apps/core/sms_http.py)"
    new = ("# system/VPN proxy settings must not intercept SMS traffic (it carries login codes)\n"
           "    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)")
    return s.replace(old, new, 1), "applied"


def fix_display_names(s):
    n = s.count('"display_name": "ب"')
    if n == 0:
        return s, "already applied"
    return s.replace('"display_name": "ب"', '"display_name": "بهرام"'), "applied"


def fix_client_names(s):
    new = s.replace('client_name="A"', 'client_name="Partner A"').replace('client_name="B"', 'client_name="Partner B"')
    return (new, "applied") if new != s else (s, "already applied")


patch("1. missing function reencrypt_text (real bug)", "apps/core/crypto.py", fix_crypto)
patch("2. SMS adapter ignores system proxy", "apps/core/sms_http.py", fix_sms_proxy)
patch("3. test data: display name too short", "apps/identity/tests/test_verification_flow.py", fix_display_names)
patch("4. test data: client name too short", "apps/partners/tests/test_partners.py", fix_client_names)

# 5. stale duplicate modules/tests that do not match the rest of the project
stale = ["apps/core/clamd.py", "apps/core/httpsms.py", "apps/core/tests/test_pure.py"]
present = [f for f in stale if os.path.exists(path(f))]
if not present:
    results.append(("5. stale duplicate files", "none found"))
else:
    refs = []
    for dirpath, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".venv", "node_modules", "_stale_backup", "web", ".git", "__pycache__")]
        for name in files:
            if not name.endswith(".py"):
                continue
            rel = os.path.relpath(os.path.join(dirpath, name), ROOT).replace(os.sep, "/")
            if rel in present:
                continue
            text = read(os.path.join(dirpath, name))
            hit = re.search(r"httpsms|core\.clamd|from apps\.core import[^\n]*clamd|import apps\.core\.clamd", text)
            if not hit and rel.startswith("apps/core/"):
                hit = re.search(r"from \.clamd|from \. import[^\n]*clamd|from \.httpsms|from \. import[^\n]*httpsms", text)
            if hit:
                refs.append(rel)
    if refs:
        results.append(("5. stale duplicate files", "NOT MOVED, other files use them: " + ", ".join(refs) + " (send me these file names)"))
    else:
        for rel in present:
            dst = os.path.join(ROOT, "_stale_backup", *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(path(rel), dst)
        results.append(("5. stale duplicate files", "moved to _stale_backup: " + ", ".join(present)))

print()
for label, status in results:
    print(f"{label}: {status}")
print("\nNow run run_check.bat again and send the new check_report.txt")
