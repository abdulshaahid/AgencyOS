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
is_ip=false
[[ $domain =~ ^[0-9]+(\.[0-9]+){3}$ ]] && is_ip=true
if [ "$domain" = localhost ]; then app_url=http://localhost:3005
elif $is_ip; then app_url="http://$domain"   # no certificate for a bare IP: plain HTTP until a domain is connected
else app_url="https://$domain"; fi

umask 077
sed -e "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$secret_key|" \
    -e "s|^FIELD_ENCRYPTION_KEY=.*|FIELD_ENCRYPTION_KEY=$fernet|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$db_password|" \
    -e "s|^DOMAIN=.*|DOMAIN=$domain|" \
    -e "s|^APP_URL=.*|APP_URL=$app_url|" \
    .env.example > .env

if $is_ip; then
  # Browsers drop Secure cookies over plain HTTP, so sign-in would not stick. Remove this line (and set the
  # domain) once HTTPS is in place: docs/HETZNER.md, "Connecting a domain later".
  printf '\n# Plain HTTP on an IP address: remove once the site has a domain and HTTPS.\nSECURE_COOKIES=false\n' >> .env
fi

echo "Wrote .env (DOMAIN=$domain, APP_URL=$app_url), readable only by you."
echo "Back up FIELD_ENCRYPTION_KEY somewhere safe: without it, stored authenticator secrets cannot be read."
[ "$domain" = localhost ] || $is_ip || echo "Production: also set ACME_EMAIL in .env (Caddy setup only)."
