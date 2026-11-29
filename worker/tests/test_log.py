from app.log import redact


def test_redacts_secret_keys_emails_and_url_credentials() -> None:
    out = redact(
        {
            "api_key": "abc",
            "Authorization": "Bearer x",
            "note": "mail me at a.b@example.com",
            "url": "postgresql://user:hunter2@db:5432/x",
            "nested": [{"password": "p"}],
            "n": 3,
        }
    )
    assert out["api_key"] == "[redacted]"
    assert out["Authorization"] == "[redacted]"
    assert out["note"] == "mail me at [email]"
    assert "hunter2" not in out["url"]
    assert out["nested"][0]["password"] == "[redacted]"
    assert out["n"] == 3


def test_database_url_gets_psycopg_driver(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.config import Settings

    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h:5432/d")
    monkeypatch.setenv("REDIS_URL", "redis://r:6379/0")
    s = Settings()  # type: ignore[call-arg]
    assert s.database_url == "postgresql+psycopg://u:p@h:5432/d"
