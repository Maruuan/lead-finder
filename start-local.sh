#!/usr/bin/env bash
# Menes Lab — run on THIS Mac/Linux computer (needs Docker Desktop / Docker running):  bash start-local.sh
set -euo pipefail
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo "Install Docker Desktop first: https://www.docker.com/products/docker-desktop/"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Start Docker, wait until it's running, then run this again."; exit 1; }
if [[ ! -f .env ]]; then
  echo "First run: creating settings (.env) with random secrets..."
  read -rp "Use demo Instagram data instead of your Apify account? [Y/n] " DEMO
  FILES="docker-compose.yml:docker-compose.fake-apify.yml"; TOKEN=""; ACTOR=""
  if [[ "${DEMO,,}" == n* ]]; then
    FILES="docker-compose.yml"
    read -rsp "Apify API token (input hidden): " TOKEN; echo
    read -rp "Apify actor id [BhJHdtyywfaBVAwA0]: " ACTOR; ACTOR="${ACTOR:-BhJHdtyywfaBVAwA0}"
  fi
  umask 077
  cat > .env <<ENV
# Created by start-local.sh. Keep this file private.
COMPOSE_PATH_SEPARATOR=:
COMPOSE_FILE=$FILES
POSTGRES_USER=igl
POSTGRES_PASSWORD=$(openssl rand -hex 24)
POSTGRES_DB=igl
ADMIN_USERNAME=admin
INTERNAL_API_TOKEN=$(openssl rand -hex 32)
APIFY_WEBHOOK_SECRET=$(openssl rand -hex 24)
APIFY_TOKEN=$TOKEN
APIFY_ACTOR_ID=$ACTOR
WEB_BIND=127.0.0.1
WEB_PORT=3000
COOKIE_SECURE=true
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=gpt-oss:20b
SEARXNG_URL=http://host.docker.internal:8080
ENV
fi
echo "Building and starting (first time: 5-10 minutes)..."
if ! { docker compose up -d --build && docker compose up -d --force-recreate --no-deps web; }; then
  echo; echo "Start failed. If it says 'port is already allocated', something else uses port 3000:"
  echo "stop it, or set WEB_PORT=3001 in .env and run this again. Otherwise send the messages above to Claude."
  exit 1
fi
for _ in $(seq 1 90); do curl -fsS -m 3 http://localhost:3000/api/health >/dev/null 2>&1 && break; sleep 2; done
echo; echo "  Menes Lab is running:  http://localhost:3000"
docker compose logs web 2>/dev/null | grep "password:" | tail -1 | sed 's/^.*| */  First login - /' || true
echo "  Stop: docker compose stop     Start again: bash start-local.sh"
