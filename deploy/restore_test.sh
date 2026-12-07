#!/usr/bin/env bash
# آزمون بازیابی: آخرین پشتیبان پایگاه داده در یک پایگاه موقت بازیابی و سلامت زنجیره ممیزی بررسی می‌شود.
# پایگاه اصلی دست نمی‌خورد. هر ماه یک بار (و پس از هر تغییر مهم) اجرا شود.
set -euo pipefail
set -a; . ./.env.prod; set +a
: "${BACKUP_DIR:?}" "${BACKUP_PASSPHRASE_FILE:?}"
COMPOSE="docker compose -f deploy/docker-compose.prod.yml --env-file .env.prod"
latest=$(ls -1t "$BACKUP_DIR"/db-*.dump.gpg | head -n1)
tmpdb="restore_check_$(date -u +%s)"
trap '$COMPOSE exec -T db psql -U "$MIGRATE_DB_USER" -d postgres -c "DROP DATABASE IF EXISTS $tmpdb" >/dev/null' EXIT

$COMPOSE exec -T db psql -U "$MIGRATE_DB_USER" -d postgres -c "CREATE DATABASE $tmpdb"
gpg --batch --pinentry-mode loopback --passphrase-file "$BACKUP_PASSPHRASE_FILE" -d "$latest" \
  | $COMPOSE exec -T db pg_restore -U "$MIGRATE_DB_USER" -d "$tmpdb" --no-owner --exit-on-error
$COMPOSE exec -T db psql -U "$MIGRATE_DB_USER" -d "$tmpdb" -tc "SELECT 'users', count(*) FROM users UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs"
$COMPOSE run --rm -e RUN_MIGRATIONS=0 -e DB_NAME="$tmpdb" -e DB_USER="$MIGRATE_DB_USER" -e DB_PASSWORD="$MIGRATE_DB_PASSWORD" app python manage.py audit_verify
echo "آزمون بازیابی موفق بود: $latest"
