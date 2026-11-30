"""Integration: worker-api startup (migrations + bootstrap) and /health."""

import pytest
from fastapi.testclient import TestClient

from app.queues import get_redis


@pytest.fixture
def redis_available() -> None:
    try:
        get_redis().ping()
    except Exception:  # noqa: BLE001
        pytest.skip("Redis not reachable; set TEST_REDIS_URL")


def test_health_ok_after_startup(
    clean_db: str, redis_available: None, capsys: pytest.CaptureFixture[str]
) -> None:
    from app.api.main import app

    with TestClient(app) as client:
        resp = client.get("/health")
    body = resp.json()
    assert resp.status_code == 200, body
    assert body["status"] == "ok"
    assert body["db"]["ok"] and body["db"]["migration"] == "0001"
    assert body["redis"]["ok"]
    # First boot on an empty users table prints the admin banner once.
    assert "admin account created" in capsys.readouterr().out
