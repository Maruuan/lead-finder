"""Maintenance scheduler (compose service "scheduler"): `python -m app.scheduler`.

A plain loop instead of `rq cron`: RQ 3.0.1's CronJob.enqueue ignores the configured serializer
(always pickle), which our JSON-only workers correctly refuse. These tasks are short DB/API checks,
so running them in-process is simpler and has no failure mode in between.
"""

from __future__ import annotations

import logging
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.config import get_settings
from app.log import setup_logging
from app.maintenance import poll_external_runs, reap_stuck_jobs, requeue_stale_queued

log = logging.getLogger("scheduler")


@dataclass
class Task:
    name: str
    fn: Callable[[], int]
    every_s: int
    next_at: float = 0.0  # run once right after start


TASKS = [
    Task("poll_external_runs", poll_external_runs, 60),
    Task("reap_stuck_jobs", reap_stuck_jobs, 300),
    Task("requeue_stale_queued", requeue_stale_queued, 300),
]


def tick(tasks: list[Task], now: float) -> None:
    for t in tasks:
        if now < t.next_at:
            continue
        t.next_at = now + t.every_s
        try:
            n = t.fn()
            if n:
                log.info("task done", extra={"task": t.name, "count": n})
        except Exception:  # one failing task must not stop the others
            log.exception("task failed", extra={"task": t.name})


def main() -> None:
    setup_logging(get_settings().log_level)
    stop = False

    def _stop(*_: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log.info("scheduler started", extra={"tasks": [t.name for t in TASKS]})
    while not stop:
        tick(TASKS, time.monotonic())
        time.sleep(1)
    log.info("scheduler stopped")


if __name__ == "__main__":
    main()
