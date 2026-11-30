"""worker-api: internal HTTP surface (never published on a host port).

Phase 1: /health, plus first-boot migrations and admin creation on startup.
Job creation, cost estimates and the Apify webhook hand-off arrive in Phase 3.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Response, status

from app.bootstrap import ensure_admin_user, run_migrations, seed_default_settings
from app.config import get_settings
from app.db import session_scope
from app.health import check_db, check_redis, worker_names
from app.logging_setup import configure_logging
from app.queues import get_redis

log = logging.getLogger("worker_api")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level, settings.secret_values())
    log.info("running migrations")
    run_migrations()
    with session_scope() as session:
        created = ensure_admin_user(session, settings.admin_username)
        seeded = seed_default_settings(session)
    log.info("bootstrap done", extra={"admin_created": created, "settings_seeded": seeded})
    yield


app = FastAPI(title="lead-finder worker-api", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.get("/health")
def health(response: Response) -> dict[str, Any]:
    redis = get_redis()
    db = check_db()
    rds = check_redis(redis)
    workers = worker_names(redis) if rds["ok"] else []
    ok = db["ok"] and rds["ok"]
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ok" if ok else "degraded",
        "service": "worker-api",
        "db": db,
        "redis": rds,
        "workers": {"count": len(workers), "names": workers},
    }
