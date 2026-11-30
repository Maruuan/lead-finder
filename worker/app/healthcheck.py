"""Container healthchecks: `python -m app.healthcheck api|worker`. Exit 0 = healthy."""

import json
import sys
import urllib.request

from app.health import this_worker_name, worker_names
from app.queues import get_redis


def api() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=4) as resp:  # noqa: S310
            return bool(resp.status == 200 and json.load(resp)["status"] == "ok")
    except Exception:  # noqa: BLE001
        return False


def worker() -> bool:
    """Healthy when this container's RQ worker is registered (RQ refreshes its TTL)."""
    return this_worker_name() in worker_names(get_redis())


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "api"
    checks = {"api": api, "worker": worker}
    sys.exit(0 if checks[target]() else 1)
