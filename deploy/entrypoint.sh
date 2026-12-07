#!/bin/sh
# اجرای مهاجرت با کاربر «مالک» (DDL) و سپس اجرای سرویس با کاربر «زمان اجرا» (بدون DDL و بدون UPDATE/DELETE روی جدول‌های فقط‌درج)
set -eu
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  : "${MIGRATE_DB_USER:?MIGRATE_DB_USER تنظیم نشده}" "${MIGRATE_DB_PASSWORD:?MIGRATE_DB_PASSWORD تنظیم نشده}"
  owner() { DB_USER="$MIGRATE_DB_USER" DB_PASSWORD="$MIGRATE_DB_PASSWORD" python manage.py "$@"; }
  owner migrate --noinput
  owner audit_install_triggers
  owner seed_roles
  owner grant_runtime_role --role "$DB_USER"
fi
exec "$@"
