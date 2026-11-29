import os

import pytest

# Integration tests need a migrated Postgres + Redis (e.g. `docker compose up -d db redis migrate`).
os.environ.setdefault("INTERNAL_API_TOKEN", "test-token-" + "x" * 32)
HAS_SERVICES = bool(os.environ.get("DATABASE_URL") and os.environ.get("REDIS_URL"))
needs_services = pytest.mark.skipif(not HAS_SERVICES, reason="DATABASE_URL/REDIS_URL not set")
