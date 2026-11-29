"""Entry point executed by RQ. Owns the job's lifecycle in the `jobs` table."""

import logging
import traceback
import uuid
from datetime import UTC, datetime

from app.config import get_settings
from app.db import session
from app.models import Job
from app.jobs.context import BudgetExceeded, JobContext, WaitingExternal
from app.jobs.registry import HANDLERS
from app.log import redact, setup_logging

log = logging.getLogger("runner")
RUNNABLE = {"queued"}  # claimed atomically (row lock); a crashed "running" job is reaped, then retried by the user


def run_job(job_id: str) -> None:
    setup_logging(get_settings().log_level)
    jid = uuid.UUID(job_id)
    now = datetime.now(UTC)
    with session() as s:
        job = s.get(Job, jid, with_for_update=True)
        if job is None:
            log.warning("job not found", extra={"job_id": job_id})
            return
        if job.status not in RUNNABLE:
            log.info("job not runnable, skipping", extra={"job_id": job_id, "status": job.status})
            return
        job.status, job.started_at, job.heartbeat_at = "running", now, now
        job.attempts = (job.attempts or 0) + 1
        job.error = job.error_trace = None
        ctx = JobContext(job_id=jid, type=job.type, params=dict(job.params or {}), apify_run_id=job.apify_run_id)

    log.info("job started", extra={"job_id": job_id, "type": ctx.type})
    status, result, error, trace = "succeeded", None, None, None
    try:
        entry = HANDLERS.get(ctx.type)
        if entry is None:
            raise KeyError(f"unknown job type: {ctx.type}")
        result = entry[0](ctx)
    except WaitingExternal as w:
        with session() as s:
            job = s.get(Job, jid)
            if job is not None:
                job.status, job.apify_run_id, job.stage = "waiting_external", w.apify_run_id, w.stage
                job.heartbeat_at = datetime.now(UTC)
        log.info("job waiting for external run", extra={"job_id": job_id, "apify_run_id": w.apify_run_id})
        return
    except BudgetExceeded as e:
        status, error = "aborted_budget", str(e)
    except Exception as e:  # one failed job must never kill the worker
        # RuntimeError/ValueError carry messages written for the user; others keep the type for debugging.
        msg = str(e) if isinstance(e, (RuntimeError, ValueError)) and str(e) else f"{type(e).__name__}: {e}"
        status, error, trace = "failed", msg[:1000], redact(traceback.format_exc())[-8000:]
        log.exception("job failed", extra={"job_id": job_id})

    with session() as s:
        job = s.get(Job, jid)
        if job is not None:
            job.status, job.result, job.error, job.error_trace = status, result, error, trace
            job.finished_at = datetime.now(UTC)
            if status == "succeeded":
                job.progress, job.stage = 100, "Done"
    log.info("job finished", extra={"job_id": job_id, "status": status})
