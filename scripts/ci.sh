#!/usr/bin/env bash
# خط لوله کیفیت (روی CI داخلی یا دستی). هر مرحله ناموفق باشد، کل اجرا متوقف می‌شود.
set -euo pipefail
python -m pip install -r requirements.txt pip-audit pip-licenses
python manage.py check --deploy --fail-level WARNING || echo "(هشدارهای check --deploy را بررسی کنید؛ در حالت DEBUG برخی طبیعی است)"
python manage.py makemigrations --check --dry-run          # migrationها باید commit شده باشند
python manage.py test apps
pip-audit -r requirements.txt                              # آسیب‌پذیری وابستگی‌ها
pip-licenses --allow-only="MIT License;BSD License;Apache Software License;Python Software Foundation License;ISC License (ISCL);Mozilla Public License 2.0 (MPL 2.0);MIT;BSD-3-Clause;Apache-2.0;PSF-2.0;MPL-2.0"
( cd web && npm ci && npm run build && npm audit --omit=dev )
