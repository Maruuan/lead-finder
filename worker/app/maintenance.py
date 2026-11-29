"""Periodic housekeeping, run by app.scheduler."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.db import session
from app.models import Job

log = logging.getLogger("maintenance")
STUCK_AFTER = timedelta(minutes=10)
EXTERNAL_GIVE_UP = timedelta(hours=3)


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


def requeue_stale_queued(older_than: timedelta = timedelta(minutes=5)) -> int:
    """Safety net: a job left 'queued' (e.g. Redis restarted, enqueue call failed) is enqueued again.
    Harmless if it is in fact still in the queue: the runner claims each job only once."""
    from app.enqueue import EnqueueError, enqueue_job

    cutoff = datetime.now(UTC) - older_than
    with session() as s:
        ids = s.execute(select(Job.id).where(Job.status == "queued", Job.updated_at < cutoff)).scalars().all()
    n = 0
    for jid in ids:
        try:
            enqueue_job(jid)
            n += 1
        except EnqueueError as e:
            log.warning("requeue failed", extra={"job_id": str(jid), "err": str(e)})
    if n:
        log.warning("re-enqueued stale queued jobs", extra={"count": n})
    return n


def resume_job(job_id: uuid.UUID) -> bool:
    """waiting_external -> queued -> enqueue. Idempotent (webhook and poller may both fire)."""
    from app.enqueue import enqueue_job

    with session() as s:
        res = s.execute(
            update(Job).where(Job.id == job_id, Job.status == "waiting_external").values(status="queued", stage="Fetching results…")
        )
        if not getattr(res, "rowcount", 0):
            return False
    enqueue_job(job_id)
    return True


def resume_by_run_id(apify_run_id: str) -> bool:
    with session() as s:
        job_id = s.execute(select(Job.id).where(Job.apify_run_id == apify_run_id, Job.status == "waiting_external")).scalar()
    return resume_job(job_id) if job_id else False


def poll_external_runs() -> int:
    """Fallback when Apify can't reach us (no PUBLIC_BASE_URL): check parked runs every minute."""
    from app.jobs.analyze_account import make_client
    from app.scraper.client import TERMINAL, ApifyError

    with session() as s:
        waiting = s.execute(select(Job.id, Job.apify_run_id, Job.heartbeat_at).where(Job.status == "waiting_external")).all()
    if not waiting:
        return 0
    client = make_client()
    resumed = 0
    for job_id, run_id, since in waiting:
        try:
            status = client.get_run(str(run_id))["status"] if run_id else None
        except ApifyError as e:
            log.warning("poll failed", extra={"job_id": str(job_id), "err": str(e)})
            continue
        if status in TERMINAL:
            resumed += int(resume_job(job_id))
        elif since and datetime.now(UTC) - since > EXTERNAL_GIVE_UP:
            with session() as s:
                s.execute(update(Job).where(Job.id == job_id).values(
                    status="failed", error=f"Apify run {run_id} still {status} after 3 h.", finished_at=datetime.now(UTC)))
    return resumed
