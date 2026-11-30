"""jobs, api_usage, settings, serp_cache."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, SmallInteger, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import (
    Base,
    CallStatus,
    CreatedAt,
    JobStatus,
    JobType,
    Jsonb,
    Provider,
    Timestamps,
    Usd,
    UsdOpt,
    UuidPk,
    pg_enum,
)


class Job(Timestamps, Base):
    """Source of truth for job state. RQ only carries job ids."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_status_created", "status", "created_at"),)

    id: Mapped[UuidPk]
    type: Mapped[JobType] = mapped_column(pg_enum(JobType, "job_type"), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        pg_enum(JobStatus, "job_status"), nullable=False, server_default=JobStatus.QUEUED
    )
    parent_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), index=True
    )
    lead_search_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lead_searches.id", ondelete="SET NULL"), index=True
    )
    params: Mapped[Jsonb]
    progress: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    progress_message: Mapped[str | None] = mapped_column(Text)
    estimated_cost_usd: Mapped[UsdOpt]
    actual_cost_usd: Mapped[Usd]
    budget_cap_usd: Mapped[UsdOpt]
    apify_run_id: Mapped[str | None] = mapped_column(Text, index=True)
    rq_job_id: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApiUsage(CreatedAt, Base):
    """One row per external call, with estimated (and, when known, actual) cost."""

    __tablename__ = "api_usage"
    __table_args__ = (
        Index("ix_api_usage_created", "created_at"),
        Index("ix_api_usage_provider_created", "provider", "created_at"),
    )

    id: Mapped[UuidPk]
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[Provider] = mapped_column(pg_enum(Provider, "provider"), nullable=False)
    operation: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str | None] = mapped_column(Text)
    units: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, server_default="0")
    unit_type: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[Jsonb]
    estimated_usd: Mapped[Usd]
    actual_usd: Mapped[UsdOpt]
    status: Mapped[CallStatus] = mapped_column(pg_enum(CallStatus, "call_status"), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)


class Setting(Base):
    """Typed key/value settings. API keys are never stored here (DECISIONS D-09)."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SerpCache(Base):
    """Search results cached per (provider, query, page) so a dork is never paid twice."""

    __tablename__ = "serp_cache"

    provider: Mapped[Provider] = mapped_column(pg_enum(Provider, "provider"), primary_key=True)
    query_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    page: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    results: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
