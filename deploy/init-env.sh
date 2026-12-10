#!/usr/bin/env bash
# Create .env for the Docker stack from .env.example, with fresh random secrets.
# Refuses to touch an existing .env: regenerating FIELD_ENCRYPTION_KEY or POSTGRES_PASSWORD would lock you out
# of existing data.
#   ./deploy/init-env.sh                      local
#   ./deploy/init-env.sh app.example.com      production hostname (sets DOMAIN and APP_URL)
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -e .env ]; then
  echo ".env already exists; not overwriting it. Edit it by hand." >&2
  exit 1
fi

rand_hex() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }
fernet_key() { head -c 32 /dev/urandom | base64 | tr '+/' '-_'; }

secret_key=$(rand_hex 32)
fernet=$(fernet_key)
db_password=$(rand_hex 24)
domain=${1:-localhost}
if [ "$domain" = localhost ]; then app_url=http://localhost:3005; else app_url="https://$domain"; fi

umask 077
sed -e "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$secret_key|" \
    -e "s|^FIELD_ENCRYPTION_KEY=.*|FIELD_ENCRYPTION_KEY=$fernet|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$db_password|" \
    -e "s|^DOMAIN=.*|DOMAIN=$domain|" \
    -e "s|^APP_URL=.*|APP_URL=$app_url|" \
    .env.example > .env

echo "Wrote .env (DOMAIN=$domain, APP_URL=$app_url), readable only by you."
echo "Back up FIELD_ENCRYPTION_KEY somewhere safe: without it, stored authenticator secrets cannot be read."
[ "$domain" = localhost ] || echo "Production: also set ACME_EMAIL in .env."
