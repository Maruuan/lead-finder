"""Redis connection and RQ queues (DECISIONS D-04)."""

from functools import lru_cache

from redis import Redis
from rq import Queue

from app.config import get_settings

QUEUE_NAMES = ("default", "media", "ai")


@lru_cache(maxsize=1)
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, socket_timeout=5, socket_connect_timeout=5)


def get_queue(name: str = "default") -> Queue:
    if name not in QUEUE_NAMES:
        raise ValueError(f"unknown queue {name!r}")
    return Queue(name, connection=get_redis())
