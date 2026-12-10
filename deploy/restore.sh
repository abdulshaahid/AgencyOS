#!/usr/bin/env bash
# Restore a database backup made by backup.sh (and optionally the uploads archive from the same run).
#   ./deploy/restore.sh backups/db-20261210-021500-nightly.sql.gz [backups/media-20261210-021500-nightly.tar.gz]
# This REPLACES the current data. The API and Celery are stopped while it runs.
set -euo pipefail
cd "$(dirname "$0")/.."

db_file=${1:?usage: restore.sh <db-backup.sql.gz> [media-backup.tar.gz]}
media_file=${2:-}
[ -f "$db_file" ] || { echo "No such file: $db_file" >&2; exit 1; }

files=(-f docker-compose.yml)
[ -f deploy/compose.prod.yml ] && [ "${LOCAL:-}" != 1 ] && files+=(-f deploy/compose.prod.yml)

read -r -p "Replace the current database with $db_file? Type 'restore' to continue: " answer
[ "$answer" = restore ] || { echo "Cancelled."; exit 1; }

./deploy/backup.sh pre-restore
docker compose "${files[@]}" stop backend worker beat
gunzip -c "$db_file" | docker compose "${files[@]}" exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
if [ -n "$media_file" ]; then
  docker compose "${files[@]}" run --rm --no-deps -T backend sh -c 'rm -rf /data/media/* && tar -C /data -xzf -' < "$media_file"
fi
docker compose "${files[@]}" up -d --no-build --wait
echo "Restored."
