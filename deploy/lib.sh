# Shared by deploy.sh, backup.sh and restore.sh (sourced, not run). Run from the deploy directory.
# Sets the array `compose` to the docker compose command for this install:
#   docker-compose.yml + DEPLOY_OVERLAY from .env (default deploy/compose.prod.yml: Caddy in front).
#   DEPLOY_OVERLAY=deploy/compose.hetzner.yml uses the host's Nginx instead (docs/HETZNER.md).
#   LOCAL=1 uses docker-compose.yml alone.

overlay=$(grep -s '^DEPLOY_OVERLAY=' .env | tail -1 | cut -d= -f2- | tr -d '"'"'"' ' || true)
overlay=${overlay:-deploy/compose.prod.yml}

compose=(docker compose -f docker-compose.yml)
if [ "${LOCAL:-}" != 1 ] && [ -f "$overlay" ]; then
  compose+=(-f "$overlay")
fi
