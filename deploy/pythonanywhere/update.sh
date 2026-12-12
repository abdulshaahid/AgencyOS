#!/usr/bin/env bash
# Update FyndBiz 360 on PythonAnywhere to the latest main branch and frontend build. Run in a Bash console:
#   bash ~/fyndbiz/deploy/pythonanywhere/update.sh
# Backs up the database first. To go back: restore a file from ~/fyndbiz-data/backups (see docs/PYTHONANYWHERE.md).
set -euo pipefail
source "$(dirname "$0")/common.sh"

[ -f "$BACKEND/.env" ] || fail "Not set up yet: run setup.sh first."
WSGI="$(find_wsgi)"

step "Code"
git -C "$APP" pull --ff-only origin "${BRANCH:-main}"
update_frontend

step "Dependencies"
"$VENV/bin/pip" install --quiet --no-cache-dir -r "$BACKEND/requirements-pythonanywhere.txt"

step "Database"
backup_db pre-update
manage migrate --noinput
manage collectstatic --noinput -v 0

step "Reload"
reload_site "$WSGI"
echo "Updated to $(git -C "$APP" log -1 --format='%h %s')."
