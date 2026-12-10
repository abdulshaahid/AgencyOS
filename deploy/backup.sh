#!/usr/bin/env bash
# Back up the database and uploaded files into ./backups, keeping the last $BACKUP_KEEP_DAYS days (default 14).
#   ./deploy/backup.sh               run by hand or nightly from cron, e.g.
#   15 2 * * * cd /opt/fyndbiz && ./deploy/backup.sh nightly >> backups/backup.log 2>&1
# Copy ./backups off the server too (object storage, another machine): a backup on the same disk is not enough.
set -euo pipefail
umask 077   # backups hold personal data: owner-only
cd "$(dirname "$0")/.."

label=${1:-manual}
keep_days=${BACKUP_KEEP_DAYS:-14}
stamp=$(date +%Y%m%d-%H%M%S)
mkdir -p backups
chmod 700 backups

files=(-f docker-compose.yml)
[ -f deploy/compose.prod.yml ] && [ "${LOCAL:-}" != 1 ] && files+=(-f deploy/compose.prod.yml)

if ! docker compose "${files[@]}" ps --status running db | grep -q db; then
  echo "Database container is not running; nothing to back up yet."
  exit 0
fi

db_file="backups/db-$stamp-$label.sql.gz"
docker compose "${files[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --clean --if-exists' \
  | gzip > "$db_file"
echo "Database: $db_file ($(du -h "$db_file" | cut -f1))"

media_file="backups/media-$stamp-$label.tar.gz"
if docker compose "${files[@]}" ps --status running backend | grep -q backend; then
  docker compose "${files[@]}" exec -T backend tar -C /data -czf - media > "$media_file"
  echo "Uploads:  $media_file ($(du -h "$media_file" | cut -f1))"
fi

find backups -name 'db-*.sql.gz' -mtime +"$keep_days" -delete
find backups -name 'media-*.tar.gz' -mtime +"$keep_days" -delete
