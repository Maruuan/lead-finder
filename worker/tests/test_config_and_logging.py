import json
import logging

import pytest

from app.config import Settings
from app.logging_setup import RedactingJsonFormatter


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgresql://u:p@h:5432/d", "postgresql+psycopg://u:p@h:5432/d"),
        ("postgres://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
        ("postgresql+psycopg://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
    ],
)
def test_sqlalchemy_url(given: str, expected: str) -> None:
    assert Settings(database_url=given).sqlalchemy_url == expected


def test_admin_username_is_normalized() -> None:
    assert Settings(database_url="x", admin_username="  Admin ").admin_username == "admin"


def test_secret_values_skip_empty_and_short() -> None:
    s = Settings(database_url="x", apify_token="apify_api_abcdef123", serper_api_key="abc")  # type: ignore[arg-type]
    assert s.secret_values() == ["apify_api_abcdef123"]


def test_formatter_redacts_secrets_in_message_and_extras() -> None:
    fmt = RedactingJsonFormatter(["sk-secret-123456", "sk-secret"])
    record = logging.makeLogRecord(
        {"msg": "calling with %s", "args": ("sk-secret-123456",), "levelname": "INFO", "name": "t"}
    )
    record.token = "sk-secret-123456"
    out = fmt.format(record)
    assert "sk-secret" not in out
    payload = json.loads(out)
    assert payload["msg"] == "calling with [REDACTED]"
    assert payload["extra"]["token"] == "[REDACTED]"
