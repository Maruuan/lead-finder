"""Dependency checks shared by worker-api /health and the worker container healthcheck."""

import socket
import time
from typing import Any

from redis import Redis
from rq import Worker
from sqlalchemy import text

from app.db import get_engine


def check_db() -> dict[str, Any]:
    started = time.perf_counter()
    try:
        with get_engine().connect() as conn:
            version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        return {"ok": True, "migration": version, "ms": _ms(started)}
    except Exception as exc:  # noqa: BLE001 - report any failure as unhealthy
        return {"ok": False, "error": type(exc).__name__, "ms": _ms(started)}


def check_redis(redis: Redis) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        redis.ping()
        return {"ok": True, "ms": _ms(started)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": type(exc).__name__, "ms": _ms(started)}


def worker_names(redis: Redis) -> list[str]:
    try:
        return sorted(w.name for w in Worker.all(connection=redis))
    except Exception:  # noqa: BLE001
        return []


def this_worker_name() -> str:
    return f"worker-{socket.gethostname()}"


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
