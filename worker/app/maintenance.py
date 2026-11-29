"""Periodic housekeeping, run by `rq cron app.cron_config`."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.db import Job, session

log = logging.getLogger("maintenance")
STUCK_AFTER = timedelta(minutes=10)


def reap_stuck_jobs() -> int:
    """Running jobs without a heartbeat for 10 min are marked failed (retry button in UI)."""
    cutoff = datetime.now(UTC) - STUCK_AFTER
    with session() as s:
        res = s.execute(
            update(Job)
            .where(Job.status == "running", Job.heartbeat_at < cutoff)
            .values(status="failed", error="Worker stopped responding (no heartbeat for 10 min).", finished_at=datetime.now(UTC))
        )
        n = int(getattr(res, "rowcount", 0) or 0)
    if n:
        log.warning("reaped stuck jobs", extra={"count": n})
    return n
