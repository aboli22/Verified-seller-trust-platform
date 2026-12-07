#!/bin/sh
# فقط هنگام ساخت اولیه پایگاه داده اجرا می‌شود: نقش زمان اجرا (بدون DDL، بدون مالکیت جدول‌ها)
set -eu
psql -v ON_ERROR_STOP=1 -v pw="$APP_DB_PASSWORD" -v appuser="$APP_DB_USER" --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE :"appuser" LOGIN PASSWORD :'pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO :"appuser";
SQL
