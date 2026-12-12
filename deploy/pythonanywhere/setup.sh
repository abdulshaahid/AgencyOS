#!/usr/bin/env bash
# One-time setup of FyndBiz 360 on PythonAnywhere (free plan works). Run in a PythonAnywhere Bash console:
#
#   git clone https://github.com/<owner>/<repo>.git ~/fyndbiz
#   bash ~/fyndbiz/deploy/pythonanywhere/setup.sh            # real use: asks you to create the first admin
#   bash ~/fyndbiz/deploy/pythonanywhere/setup.sh --demo     # public demo: demo data and demo accounts
#
# Before running: create the web app (Web tab → Add a new web app → Manual configuration → Python 3.13 or 3.12).
# Safe to run again: it keeps the existing .env, database and uploads. For later updates use update.sh.
# Full guide: docs/PYTHONANYWHERE.md
set -euo pipefail
source "$(dirname "$0")/common.sh"

DEMO=0
[ "${1:-}" = "--demo" ] && DEMO=1

step "Web app"
WSGI="$(find_wsgi)"
DOMAIN="$(domain_of "$WSGI")"
echo "Domain: $DOMAIN   (WSGI file: $WSGI)"

step "Python"
PY=""
for v in 3.13 3.12; do
  if command -v "python$v" >/dev/null 2>&1; then PY="python$v"; break; fi
done
[ -n "$PY" ] || fail "Python 3.12 or newer is needed (Django 6). On the Account page → System image, switch to the
       newest image, then run this again."
echo "Using $PY. The web app (Web tab) must use the same version: Python ${PY#python}."

step "Frontend (static build from the '$FRONT_BRANCH' branch)"
update_frontend

step "Virtualenv and dependencies ($VENV)"
[ -x "$VENV/bin/python" ] || "$PY" -m venv "$VENV"
"$VENV/bin/pip" install --quiet --no-cache-dir --upgrade pip
"$VENV/bin/pip" install --quiet --no-cache-dir -r "$BACKEND/requirements-pythonanywhere.txt"

step "Settings ($BACKEND/.env)"
mkdir -p "$DATA/media" "$DATA/cache"
chmod 700 "$DATA"
if [ -f "$BACKEND/.env" ]; then
  echo "Keeping the existing .env (secrets must not change once data exists)."
else
  umask 077
  "$VENV/bin/python" - "$BACKEND/.env" "$DOMAIN" "$DATA" "$FRONT" <<'PY'
import base64, os, secrets, sys
path, domain, data, front = sys.argv[1:]
url = f"https://{domain}"
values = {
    "APP_ENV": "production",
    "DJANGO_DEBUG": "false",
    "DJANGO_SECRET_KEY": secrets.token_hex(32),
    # Encrypts authenticator secrets. Never change or lose it once people have enrolled in MFA.
    "FIELD_ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),
    "DJANGO_ALLOWED_HOSTS": domain,
    "APP_URL": url,
    "CSRF_TRUSTED_ORIGINS": url,
    "CORS_ALLOWED_ORIGINS": url,
    "DATABASE_URL": f"sqlite:///{data}/db.sqlite3",
    "MEDIA_ROOT": f"{data}/media",
    "CACHE_DIR": f"{data}/cache",
    "FRONTEND_DIR": front,
    # No worker or scheduler processes on this plan: tasks run inline, periodic jobs during requests.
    "CELERY_TASK_ALWAYS_EAGER": "true",
    "CELERY_BROKER_URL": "memory://",
    "INLINE_SCHEDULER": "true",
    # PythonAnywhere's proxy adds the visitor's address to X-Forwarded-For.
    "TRUSTED_PROXY_COUNT": "1",
    "SECURE_COOKIES": "true",
}
with open(path, "w") as f:
    f.write("# Written by deploy/pythonanywhere/setup.sh. Keep a copy somewhere safe (password manager).\n")
    f.writelines(f"{k}={v}\n" for k, v in values.items())
PY
  chmod 600 "$BACKEND/.env"
  echo "Wrote .env with new secrets. Save a copy of it in your password manager."
fi

step "Database"
backup_db pre-setup
manage migrate --noinput
manage collectstatic --noinput -v 0
echo "Database: $DATA/db.sqlite3"

step "Accounts"
USERS="$(manage shell -c "from apps.accounts.models import User; print(User.objects.count())" 2>/dev/null | tail -1)"
if [ "$DEMO" = 1 ]; then
  if [ "$USERS" != "0" ]; then
    echo "The database already has $USERS people; not loading demo data over it."
  else
    manage seed_demo | tail -1
    # A public demo signs in with the published demo passwords. Remove the demo authenticators (their secrets are
    # unknown to visitors) and do not force privileged demo accounts to enrol one.
    manage shell -c "from apps.accounts.models import MFADevice; MFADevice.objects.all().delete()" >/dev/null
    grep -q '^MFA_REQUIRED_FOR_PRIVILEGED=' "$BACKEND/.env" || echo "MFA_REQUIRED_FOR_PRIVILEGED=false" >> "$BACKEND/.env"
    echo "Demo loaded. Every demo account uses the password Agency@2026. Do not put real data on this site."
  fi
elif [ "$USERS" = "0" ]; then
  echo "Create the first administrator (sign in with this email; you will set up an authenticator app):"
  manage createsuperuser
else
  echo "$USERS people already exist."
fi

step "WSGI file"
[ -f "$WSGI.orig" ] || cp "$WSGI" "$WSGI.orig"
cat > "$WSGI" <<EOF
# FyndBiz 360 on PythonAnywhere. Written by deploy/pythonanywhere/setup.sh (the original is saved as .orig).
# Settings live in $BACKEND/.env, not here.
import os
import sys

BACKEND = "$BACKEND"
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
EOF
reload_site "$WSGI"

step "Disk use (free plan limit: 512 MB)"
du -sh "$APP" "$FRONT" "$DATA" "$VENV" 2>/dev/null
du -sh "$HOME" 2>/dev/null | sed 's/^/total: /'

cat <<EOF

$(printf '\033[1m')Almost done. On the Web tab:$(printf '\033[0m')
  1. Virtualenv:  $VENV
  2. Python version: ${PY#python}
  3. Security → Force HTTPS: on
  4. Press Reload, then open https://$DOMAIN
  Optional, faster: Static files → URL /_next/static/  Directory $FRONT/_next/static/
                                    URL /static/        Directory $BACKEND/staticfiles/
Problems? Web tab → Log files → Error log.   Later updates:  bash $APP/deploy/pythonanywhere/update.sh
EOF
