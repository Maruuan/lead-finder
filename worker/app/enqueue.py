"""Shared enqueue logic (worker-api and scheduler)."""

import uuid

from app.db import session
from app.models import Job
from app.jobs.registry import queue_for
from app.queue import get_queue

JOB_TIMEOUT_S = 60 * 60  # long video pipelines; individual steps have their own timeouts


class EnqueueError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def enqueue_job(job_id: uuid.UUID) -> str:
    with session() as s:
        job = s.get(Job, job_id)
        if job is None:
            raise EnqueueError(404, "job not found")
        if job.status != "queued":
            raise EnqueueError(409, f"job is {job.status}")
        try:
            queue_name = queue_for(job.type)
        except KeyError as e:
            raise EnqueueError(422, str(e)) from e
    # A fresh RQ id per enqueue (a job is enqueued again when it resumes after an Apify run).
    # Exactly-once execution is guaranteed by the runner's atomic queued -> running claim, not by RQ.
    get_queue(queue_name).enqueue_call(
        "app.jobs.runner.run_job",
        args=(str(job_id),),
        job_id=f"{job_id}_{uuid.uuid4().hex[:8]}",
        timeout=JOB_TIMEOUT_S,
        result_ttl=3600,
        failure_ttl=7 * 86400,
    )
    return queue_name
