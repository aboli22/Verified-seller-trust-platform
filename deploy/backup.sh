#!/usr/bin/env bash
# پشتیبان رمزشده از پایگاه داده و اسناد. اجرا از ریشه پروژه (cron روزانه).
# نیازمندی: BACKUP_DIR و BACKUP_PASSPHRASE_FILE (فایل عبارت رمز، chmod 600، خارج از سرور اصلی هم نگه‌داری شود).
set -euo pipefail
set -a; . ./.env.prod; set +a
: "${BACKUP_DIR:?}" "${BACKUP_PASSPHRASE_FILE:?}"
COMPOSE="docker compose -f deploy/docker-compose.prod.yml --env-file .env.prod"
ts=$(date -u +%Y%m%dT%H%M%SZ)
umask 077
mkdir -p "$BACKUP_DIR"
enc() { gpg --batch --yes --pinentry-mode loopback --passphrase-file "$BACKUP_PASSPHRASE_FILE" --symmetric --cipher-algo AES256 -o "$1"; }

$COMPOSE exec -T db pg_dump -U "$MIGRATE_DB_USER" -d "$DB_NAME" -Fc | enc "$BACKUP_DIR/db-$ts.dump.gpg"
$COMPOSE exec -T app tar -C /var/lib/dcitp -cz private | enc "$BACKUP_DIR/docs-$ts.tar.gz.gpg"
( cd "$BACKUP_DIR" && sha256sum "db-$ts.dump.gpg" "docs-$ts.tar.gz.gpg" > "SHA256-$ts.txt" )
find "$BACKUP_DIR" -type f \( -name '*.gpg' -o -name 'SHA256-*.txt' \) -mtime +"${RETENTION_DAYS:-30}" -delete
echo "پشتیبان $ts ساخته شد."
echo "یادآوری: FIELD_ENCRYPTION_KEYS داخل پشتیبان نیست و باید جداگانه و امن نگهداری شود."
