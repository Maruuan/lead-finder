#!/usr/bin/env bash
# Pull the latest code and rebuild/restart. Data (database, media) is kept.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
git pull --ff-only
docker compose up -d --build --remove-orphans
docker image prune -f >/dev/null
docker compose ps
