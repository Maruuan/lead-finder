"""SQLAlchemy mapping of tables owned by Prisma migrations (DECISIONS D-03)."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, SmallInteger, String, create_engine, func, text
from sqlalchemy.dialects.postgresql import ENUM, JSONB, NUMERIC, TIMESTAMP, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import get_settings

JOB_STATUSES = ("queued", "running", "waiting_external", "succeeded", "failed", "canceled", "aborted_budget")
JobStatusEnum = ENUM(*JOB_STATUSES, name="job_status", create_type=False)


class Base(DeclarativeBase):
    pass


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    type: Mapped[str] = mapped_column(String)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(JobStatusEnum)
    progress: Mapped[int] = mapped_column(SmallInteger)
    stage: Mapped[str | None] = mapped_column(String)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(String)
    error_trace: Mapped[str | None] = mapped_column(String)
    attempts: Mapped[int] = mapped_column(SmallInteger)
    apify_run_id: Mapped[str | None] = mapped_column(String)
    budget_cap_usd: Mapped[Decimal | None] = mapped_column(NUMERIC(10, 4))
    spent_usd: Mapped[Decimal] = mapped_column(NUMERIC(10, 5))
    heartbeat_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    # Prisma's @updatedAt is client-side (no DB default), so the worker must set it itself.
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), default=func.now(), onupdate=func.now())


@lru_cache
def engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=5, max_overflow=5)


@lru_cache
def _factory() -> sessionmaker[Session]:
    return sessionmaker(engine(), expire_on_commit=False)


@contextmanager
def session() -> Iterator[Session]:
    s = _factory()()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def ping_db() -> bool:
    try:
        with engine().connect() as c:
            c.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
