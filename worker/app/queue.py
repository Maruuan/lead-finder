"""RQ queues. JSON serializer only: jobs carry nothing but our job UUID."""

from functools import lru_cache

from redis import Redis
from rq import Queue

from app.config import get_settings

QUEUES = ("default", "media", "ai")
SERIALIZER = "json"


@lru_cache
def redis_conn() -> Redis:
    return Redis.from_url(get_settings().redis_url, socket_timeout=5, socket_connect_timeout=3)


def get_queue(name: str = "default") -> Queue:
    if name not in QUEUES:
        raise ValueError(f"unknown queue {name}")
    return Queue(name, connection=redis_conn(), serializer=SERIALIZER)


def ping_redis() -> bool:
    try:
        return bool(redis_conn().ping())
    except Exception:
        return False
