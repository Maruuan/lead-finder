"""End-to-end: insert job row → worker-api enqueue → RQ worker (burst) → row updated."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import needs_services


def _client() -> TestClient:
    from app.api import app

    return TestClient(app)


def _token() -> dict[str, str]:
    from app.config import get_settings

    return {"X-Internal-Token": get_settings().internal_api_token}


def _insert_job(job_type: str = "ping") -> uuid.UUID:
    from app.db import engine

    jid = uuid.uuid4()
    with engine().begin() as c:
        c.execute(
            text("INSERT INTO jobs (id, type, updated_at) VALUES (:id, :t, now())"),
            {"id": jid, "t": job_type},
        )
    return jid


def _job(jid: uuid.UUID) -> dict[str, object]:
    from app.db import engine

    with engine().connect() as c:
        row = c.execute(text("SELECT status, progress, result, error FROM jobs WHERE id=:id"), {"id": jid}).mappings().one()
    return dict(row)


@needs_services
def test_health() -> None:
    r = _client().get("/health")
    assert r.status_code == 200
    assert r.json()["db"] is True and r.json()["redis"] is True


@needs_services
def test_enqueue_requires_token() -> None:
    jid = _insert_job()
    assert _client().post(f"/jobs/{jid}/enqueue").status_code == 401
    assert _client().post(f"/jobs/{jid}/enqueue", headers={"X-Internal-Token": "nope"}).status_code == 401


@needs_services
def test_enqueue_rejects_unknown_or_bad_ids() -> None:
    assert _client().post("/jobs/not-a-uuid/enqueue", headers=_token()).status_code == 404
    assert _client().post(f"/jobs/{uuid.uuid4()}/enqueue", headers=_token()).status_code == 404
    bad = _insert_job("does_not_exist")
    assert _client().post(f"/jobs/{bad}/enqueue", headers=_token()).status_code == 422


@needs_services
def test_ping_job_runs_end_to_end() -> None:
    from rq import SimpleWorker

    from app.queue import QUEUES, get_queue, redis_conn

    jid = _insert_job()
    r = _client().post(f"/jobs/{jid}/enqueue", headers=_token())
    assert r.status_code == 202, r.text
    SimpleWorker([get_queue(q) for q in QUEUES], connection=redis_conn(), serializer="json").work(burst=True)
    job = _job(jid)
    assert job["status"] == "succeeded", job
    assert job["progress"] == 100
    assert isinstance(job["result"], dict) and job["result"]["pong"] is True
    assert _client().post(f"/jobs/{jid}/enqueue", headers=_token()).status_code == 409


@needs_services
def test_reaper_fails_jobs_without_heartbeat() -> None:
    from app.db import engine
    from app.maintenance import reap_stuck_jobs

    jid = _insert_job()
    with engine().begin() as c:
        c.execute(
            text("UPDATE jobs SET status='running', heartbeat_at=now() - interval '11 minutes' WHERE id=:id"),
            {"id": jid},
        )
    assert reap_stuck_jobs() >= 1
    assert _job(jid)["status"] == "failed"


@needs_services
def test_double_enqueue_runs_once_and_resume_can_reenqueue() -> None:
    """Regression: a job enqueued twice (resume after Apify, requeue safety net) must execute once."""
    from rq import SimpleWorker

    from app.db import engine
    from app.enqueue import enqueue_job
    from app.queue import QUEUES, get_queue, redis_conn

    jid = _insert_job()
    enqueue_job(jid)
    enqueue_job(jid)  # used to raise DuplicateJobError
    SimpleWorker([get_queue(q) for q in QUEUES], connection=redis_conn(), serializer="json").work(burst=True)
    with engine().connect() as c:
        attempts = c.execute(text("SELECT attempts, status FROM jobs WHERE id=:id"), {"id": jid}).one()
    assert attempts == (1, "succeeded")
