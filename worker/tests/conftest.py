"""Test configuration.

Integration tests need PostgreSQL and Redis. They use TEST_DATABASE_URL (a
throw-away database that is dropped and recreated per test session) and
TEST_REDIS_URL, and are skipped when those servers are unreachable.
"""

import os
from collections.abc import Iterator

import psycopg
import pytest
from psycopg import sql

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://leadfinder:devpass@localhost:5432/leadfinder_test"
)
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")

# Settings are read from the environment; point them at the test servers before
# any app module caches them.
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["REDIS_URL"] = TEST_REDIS_URL
os.environ.setdefault("ADMIN_USERNAME", "admin")


def _admin_url(url: str) -> tuple[str, str]:
    base, dbname = url.rsplit("/", 1)
    return f"{base}/postgres", dbname


def _db_available() -> bool:
    try:
        psycopg.connect(_admin_url(TEST_DB_URL)[0], connect_timeout=2).close()
        return True
    except psycopg.OperationalError:
        return False


@pytest.fixture(scope="session")
def database() -> Iterator[str]:
    if not _db_available():
        pytest.skip("PostgreSQL not reachable; set TEST_DATABASE_URL")
    admin_url, dbname = _admin_url(TEST_DB_URL)
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(dbname))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(dbname)))

    from app.bootstrap import run_migrations

    run_migrations()
    yield TEST_DB_URL


@pytest.fixture
def clean_db(database: str) -> Iterator[str]:
    """Empty every application table before the test (schema stays)."""
    from sqlalchemy import text

    from app.db import get_engine
    from app.db.models import Base

    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    yield database
