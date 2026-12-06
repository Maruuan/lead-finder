"""Phase 3: ScraperClient + analyze_account job against the fake Apify API (real Postgres/Redis)."""

from __future__ import annotations

import socket
import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from tests.conftest import needs_services

pytestmark = needs_services


@pytest.fixture(scope="module")
def fake_apify() -> Iterator[str]:
    import uvicorn

    from devtools.fake_apify import app

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True


@pytest.fixture(autouse=True)
def env(fake_apify: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from app.config import get_settings

    monkeypatch.setenv("APIFY_TOKEN", "test-token")
    monkeypatch.setenv("APIFY_ACTOR_ID", "me/ig-lead-finder")
    monkeypatch.setenv("APIFY_API_BASE_URL", fake_apify)
    monkeypatch.setenv("MEDIA_ROOT", str(tmp_path))
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _uname() -> str:
    return "demo_" + uuid.uuid4().hex[:10]


def _job(job_type: str, params: dict[str, Any]) -> uuid.UUID:
    from app.db import session
    from app.models import Job

    with session() as s:
        j = Job(type=job_type, params=params)
        s.add(j)
        s.flush()
        return j.id


def _row(sql: str, **kw: Any) -> dict[str, Any]:
    from app.db import engine

    with engine().connect() as c:
        return dict(c.execute(text(sql), kw).mappings().one())


def _rows(sql: str, **kw: Any) -> list[dict[str, Any]]:
    from app.db import engine

    with engine().connect() as c:
        return [dict(r) for r in c.execute(text(sql), kw).mappings().all()]


def _state(base: str) -> dict[str, Any]:
    return dict(httpx.get(f"{base}/_state").json())


def _work() -> None:
    from rq import SimpleWorker

    from app.queue import QUEUES, get_queue, redis_conn

    SimpleWorker([get_queue(q) for q in QUEUES], connection=redis_conn(), serializer="json").work(burst=True)


def test_analyze_sync_happy_path_ingests_everything(fake_apify: str, tmp_path: Path) -> None:
    from app.jobs.runner import run_job

    u = _uname()
    jid = _job("analyze_account", {"username": "@" + u.upper(), "max_posts": 30})
    run_job(str(jid))
    job = _row("SELECT status, error, result, spent_usd FROM jobs WHERE id=:i", i=jid)
    assert job["status"] == "succeeded", job["error"]
    assert job["result"]["posts"] == 3 and job["result"]["media_files"] == 5
    assert float(job["spent_usd"]) == pytest.approx(0.086, abs=1e-4)  # 0.004 own run + 0.082 sub-actors

    acc = _row("SELECT * FROM accounts WHERE username=:u", u=u)
    assert acc["is_seed"] and acc["email"] == "hello@demo-bakery.ae" and acc["detected_region"] == "AE"
    assert acc["last_scraped_at"] is not None and acc["profile_pic_asset_id"] is not None
    posts = {p["type"]: p for p in _rows("SELECT * FROM posts WHERE account_id=:a", a=acc["id"])}
    assert posts["carousel"]["likes"] is None  # hidden likes stay null
    assert posts["reel"]["views"] == 15230 and not posts["reel"]["is_light"] and posts["image"]["likes"] == 240
    media = _rows("SELECT m.kind, m.local_path, m.slide_index FROM media_assets m JOIN posts p ON p.id=m.post_id WHERE p.account_id=:a "
                  "ORDER BY p.ig_post_id, m.slide_index", a=acc["id"])
    assert [m["kind"] for m in media] == ["image", "image", "image", "video", "thumbnail"]
    assert all((tmp_path / m["local_path"]).exists() for m in media)

    req = _state(fake_apify)["requests"][-1]
    assert req["endpoint"] == "run-sync" and req["actor"] == "me~ig-lead-finder"
    assert req["input"]["mode"] == "analyze_account" and req["input"]["seedUsername"] == u and "maxTotalChargeUsd" in req["params"]
    usage = _rows("SELECT provider, operation, actual_usd FROM api_usage WHERE job_id=:i ORDER BY id", i=jid)
    assert [(x["provider"], x["operation"]) for x in usage] == [("apify", "actor:analyze_account"), ("apify", "kv_download")]


def test_cache_window_skips_scrape_and_refresh_forces_it(fake_apify: str) -> None:
    from app.jobs.runner import run_job

    u = _uname()
    run_job(str(_job("analyze_account", {"username": u})))
    n = len(_state(fake_apify)["requests"])
    cached = _job("analyze_account", {"username": u})
    run_job(str(cached))
    assert _row("SELECT result FROM jobs WHERE id=:i", i=cached)["result"]["cached"] is True
    assert len(_state(fake_apify)["requests"]) == n  # nothing paid
    forced = _job("analyze_account", {"username": u, "force_refresh": True})
    run_job(str(forced))
    assert _row("SELECT status FROM jobs WHERE id=:i", i=forced)["status"] == "succeeded"
    assert len(_state(fake_apify)["requests"]) == n + 1
    assert len(_rows("SELECT p.id FROM posts p JOIN accounts a ON a.id=p.account_id WHERE a.username=:u", u=u)) == 3  # upsert, no dupes


def test_private_account_fails_with_clear_message() -> None:
    from app.jobs.runner import run_job

    jid = _job("analyze_account", {"username": "private_acc"})
    run_job(str(jid))
    job = _row("SELECT status, error FROM jobs WHERE id=:i", i=jid)
    assert job["status"] == "failed" and "private" in job["error"]
    assert _rows("SELECT operation FROM api_usage WHERE job_id=:i", i=jid)[0]["operation"] == "actor:analyze_account"  # cost still logged


def test_sync_timeout_parks_job_and_poller_resumes_it() -> None:
    from app.jobs.runner import run_job
    from app.maintenance import poll_external_runs

    jid = _job("analyze_account", {"username": "slow_acc", "force_refresh": True})
    run_job(str(jid))
    job = _row("SELECT status, apify_run_id FROM jobs WHERE id=:i", i=jid)
    assert job["status"] == "waiting_external" and job["apify_run_id"]
    poll_external_runs()  # 1st status check: still RUNNING
    assert _row("SELECT status FROM jobs WHERE id=:i", i=jid)["status"] == "waiting_external"
    poll_external_runs()  # 2nd: finished -> re-queued
    assert _row("SELECT status FROM jobs WHERE id=:i", i=jid)["status"] == "queued"
    _work()
    job = _row("SELECT status, error, result FROM jobs WHERE id=:i", i=jid)
    assert job["status"] == "succeeded", job["error"]
    assert job["result"]["account_username"] == "slow_acc"


def test_large_job_goes_async_with_webhook_and_resumes_via_api(fake_apify: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from app.api import app
    from app.config import get_settings
    from app.jobs.runner import run_job

    monkeypatch.setenv("PUBLIC_BASE_URL", "https://leads.example.com")
    monkeypatch.setenv("APIFY_WEBHOOK_SECRET", "s3cret-value")
    get_settings.cache_clear()
    u = _uname()
    jid = _job("analyze_account", {"username": u, "max_posts": 100})
    run_job(str(jid))
    job = _row("SELECT status, apify_run_id FROM jobs WHERE id=:i", i=jid)
    assert job["status"] == "waiting_external"
    hook = _state(fake_apify)["webhooks"][-1][0]
    assert hook["requestUrl"] == "https://leads.example.com/api/webhooks/apify"
    assert '"X-Apify-Webhook-Secret": "s3cret-value"' in hook["headersTemplate"]
    assert "ACTOR.RUN.SUCCEEDED" in hook["eventTypes"] and "ACTOR.RUN.FAILED" in hook["eventTypes"]

    api = TestClient(app)
    hdr = {"X-Internal-Token": get_settings().internal_api_token}
    assert api.post(f"/apify/runs/{job['apify_run_id']}/finished").status_code == 401
    for _ in range(2):  # advance the fake run to SUCCEEDED
        httpx.get(f"{fake_apify}/v2/actor-runs/{job['apify_run_id']}", headers={"Authorization": "Bearer test-token"})
    assert api.post(f"/apify/runs/{job['apify_run_id']}/finished", headers=hdr).json() == {"resumed": True}
    assert api.post(f"/apify/runs/{job['apify_run_id']}/finished", headers=hdr).json() == {"resumed": False}  # idempotent
    _work()
    assert _row("SELECT status FROM jobs WHERE id=:i", i=jid)["status"] == "succeeded"


def test_monthly_budget_cap_blocks_before_any_paid_call(fake_apify: str) -> None:
    from app.db import engine
    from app.jobs.runner import run_job

    with engine().begin() as c:
        c.execute(text("INSERT INTO settings (key, value, updated_at) VALUES ('budget', '{\"monthly_cap_usd\": 0.0001}', now()) "
                       "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value"))
    try:
        n = len(_state(fake_apify)["requests"])
        jid = _job("analyze_account", {"username": _uname()})
        run_job(str(jid))
        job = _row("SELECT status, error FROM jobs WHERE id=:i", i=jid)
        assert job["status"] == "aborted_budget" and "Monthly budget" in job["error"]
        assert len(_state(fake_apify)["requests"]) == n
    finally:
        with engine().begin() as c:
            c.execute(text("DELETE FROM settings WHERE key='budget'"))


def test_client_retry_rules() -> None:
    from app.scraper.client import ApifyError, ScraperClient

    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(f"{req.method} {req.url.path}")
        if req.url.path.endswith("/runs") and req.method == "POST":
            return httpx.Response(503)
        if "actor-runs" in req.url.path:
            return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, json={"data": {"id": "r", "status": "SUCCEEDED"}})
        return httpx.Response(401, json={"error": {"message": "bad token"}})

    c = ScraperClient("t", "me/x", "https://api.test", http=httpx.Client(transport=httpx.MockTransport(handler)))
    import app.scraper.client as mod

    mod._backoff = lambda attempt: None  # type: ignore[assignment]
    with pytest.raises(ApifyError) as e:
        c.start({}, max_charge_usd=1)
    assert e.value.status_code == 503 and calls == ["POST /v2/actors/me~x/runs"]  # never retried: could start a 2nd paid run
    assert c.get_run("r")["status"] == "SUCCEEDED"  # GETs retry through 5xx
    calls.clear()
    with pytest.raises(ApifyError) as e2:
        c.dataset_items("d")
    assert e2.value.status_code == 401 and len(calls) == 1  # 4xx: no retry
