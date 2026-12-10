#!/usr/bin/env bash
# Deploy (or roll back to) one image tag on the production server. Run from the deploy directory, which holds
# docker-compose.yml, deploy/ and .env. The CD pipeline calls this; you can run it by hand too:
#   ./deploy/deploy.sh sha-1a2b3c4     deploy that build
#   ./deploy/deploy.sh                 redeploy the tag already in .env
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || { echo "No .env here. Create it with ./deploy/init-env.sh <domain>" >&2; exit 1; }

if [ $# -ge 1 ]; then
  tag=$1
  if grep -q '^IMAGE_TAG=' .env; then
    sed -i.bak "s|^IMAGE_TAG=.*|IMAGE_TAG=$tag|" .env && rm -f .env.bak
  else
    echo "IMAGE_TAG=$tag" >> .env
  fi
fi

compose=(docker compose -f docker-compose.yml -f deploy/compose.prod.yml)
previous=$(docker inspect --format '{{.Config.Image}}' fyndbiz-backend-1 2>/dev/null || echo none)
echo "Currently running: $previous"
echo "Deploying: $(grep '^IMAGE_PREFIX=' .env | cut -d= -f2)/*:$(grep '^IMAGE_TAG=' .env | cut -d= -f2)"

"${compose[@]}" pull --quiet
# Back up the database before migrations touch it.
"$(dirname "$0")/backup.sh" pre-deploy
# --wait returns once every service is healthy (and fails if one is not); migrate runs first.
"${compose[@]}" up -d --no-build --remove-orphans --wait --wait-timeout 300

echo "Deployed. Health:"
"${compose[@]}" exec -T backend python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/health/ready', timeout=10).read().decode())"
docker image prune -f >/dev/null
