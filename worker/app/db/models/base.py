"""Declarative base, shared column helpers and enums."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from sqlalchemy import DateTime, Enum, MetaData, Numeric, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Deterministic constraint names so Alembic diffs are stable.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

UuidPk = Annotated[
    uuid.UUID,
    mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
]
Usd = Annotated[Decimal, mapped_column(Numeric(12, 6), nullable=False, server_default="0")]
UsdOpt = Annotated[Decimal | None, mapped_column(Numeric(12, 6))]
Jsonb = Annotated[dict[str, Any], mapped_column(JSONB, nullable=False, server_default="{}")]
JsonbList = Annotated[list[Any], mapped_column(JSONB, nullable=False, server_default="[]")]


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Kept current by the set_updated_at() trigger (see migration), so writes from
    # Prisma (web) and SQLAlchemy (worker) behave the same.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CreatedAt:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


def pg_enum(cls: type[enum.Enum], name: str) -> Enum:
    """Postgres enum stored by value (lower-case strings)."""
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class AccountKind(enum.StrEnum):
    SEED = "seed"
    LEAD = "lead"
    BOTH = "both"


class PostType(enum.StrEnum):
    IMAGE = "image"
    CAROUSEL = "carousel"
    REEL = "reel"
    VIDEO = "video"


class MediaKind(enum.StrEnum):
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    KEYFRAME = "keyframe"
    THUMBNAIL = "thumbnail"
    PROFILE_PIC = "profile_pic"


class MediaStatus(enum.StrEnum):
    PENDING = "pending"
    STORED = "stored"
    DELETED = "deleted"
    FAILED = "failed"


class ResultStatus(enum.StrEnum):
    PENDING = "pending"
    OK = "ok"
    FAILED = "failed"


class LeadSearchStatus(enum.StrEnum):
    DRAFT = "draft"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class LeadStatus(enum.StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    REPLIED = "replied"
    WON = "won"
    LOST = "lost"


class LeadSource(enum.StrEnum):
    RELATED_PROFILES = "related_profiles"
    SEARCH = "search"
    HASHTAG = "hashtag"
    GOOGLE = "google"


class LeadEventType(enum.StrEnum):
    CREATED = "created"
    FOUND_AGAIN = "found_again"
    STATUS_CHANGED = "status_changed"
    NOTE_UPDATED = "note_updated"
    QUALIFIED = "qualified"
    ENRICHED = "enriched"
    DEEP_ANALYZED = "deep_analyzed"
    EXPORTED = "exported"
    CONTACT_PURGED = "contact_purged"


class JobType(enum.StrEnum):
    ANALYZE_ACCOUNT = "analyze_account"
    ANALYZE_POSTS = "analyze_posts"
    SCORE_ACCOUNT = "score_account"
    BUILD_REPORT = "build_report"
    RENDER_PDF = "render_pdf"
    FIND_LEADS = "find_leads"
    ENRICH_LEADS = "enrich_leads"
    QUALIFY_LEADS = "qualify_leads"
    DEEP_ANALYZE_LEAD = "deep_analyze_lead"
    PURGE_RETENTION = "purge_retention"
    DELETE_ACCOUNT_DATA = "delete_account_data"
    DELETE_LEAD_DATA = "delete_lead_data"


class JobStatus(enum.StrEnum):
    QUEUED = "queued"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    RUNNING = "running"
    AWAITING_WEBHOOK = "awaiting_webhook"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Provider(enum.StrEnum):
    APIFY = "apify"
    GEMINI = "gemini"
    ANTHROPIC = "anthropic"
    OLLAMA = "ollama"
    SERPER = "serper"
    SERPAPI = "serpapi"
    DECODO = "decodo"


class CallStatus(enum.StrEnum):
    OK = "ok"
    ERROR = "error"
