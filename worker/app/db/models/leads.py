"""lead_searches, leads, lead_search_results, lead_events."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, SmallInteger, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import (
    Base,
    CreatedAt,
    Jsonb,
    JsonbList,
    LeadEventType,
    LeadSearchStatus,
    LeadSource,
    LeadStatus,
    Timestamps,
    Usd,
    UsdOpt,
    UuidPk,
    pg_enum,
)


class LeadSearch(Timestamps, Base):
    __tablename__ = "lead_searches"

    id: Mapped[UuidPk]
    seed_account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), index=True
    )
    channels: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    hashtags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    dork_queries: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    filters: Mapped[Jsonb]
    status: Mapped[LeadSearchStatus] = mapped_column(
        pg_enum(LeadSearchStatus, "lead_search_status"),
        nullable=False,
        server_default=LeadSearchStatus.DRAFT,
    )
    estimated_cost_usd: Mapped[UsdOpt]
    actual_cost_usd: Mapped[Usd]
    budget_cap_usd: Mapped[UsdOpt]
    counts: Mapped[Jsonb]
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Lead(Timestamps, Base):
    """One row per lead account (global dedupe across searches and channels)."""

    __tablename__ = "leads"

    id: Mapped[UuidPk]
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    status: Mapped[LeadStatus] = mapped_column(
        pg_enum(LeadStatus, "lead_status"),
        nullable=False,
        server_default=LeadStatus.NEW,
        index=True,
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    fit_score: Mapped[int | None] = mapped_column(SmallInteger, index=True)
    opportunity_score: Mapped[int | None] = mapped_column(SmallInteger, index=True)
    fit_reasons: Mapped[JsonbList]
    opportunity_reasons: Mapped[JsonbList]
    pitch_angle: Mapped[str | None] = mapped_column(Text)
    suggested_service: Mapped[str | None] = mapped_column(Text)
    qualification_prompt_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prompt_versions.id", ondelete="RESTRICT")
    )
    qualified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contact_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LeadSearchResult(CreatedAt, Base):
    """Which search found which lead, through which channel, and why."""

    __tablename__ = "lead_search_results"

    lead_search_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lead_searches.id", ondelete="CASCADE"), primary_key=True
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), primary_key=True
    )
    source: Mapped[LeadSource] = mapped_column(pg_enum(LeadSource, "lead_source"), nullable=False)
    match_reasons: Mapped[JsonbList]


class LeadEvent(CreatedAt, Base):
    """Append-only audit trail for a lead."""

    __tablename__ = "lead_events"

    id: Mapped[UuidPk]
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[LeadEventType] = mapped_column(
        pg_enum(LeadEventType, "lead_event_type"), nullable=False
    )
    from_value: Mapped[str | None] = mapped_column(Text)
    to_value: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[Jsonb]
