"""SQLAlchemy mappings of the Prisma-owned tables the worker touches.

Prisma's @updatedAt is client-side, so every mapping sets updated_at itself.
tests/test_models_match_db.py fails if a column here drifts from the migrated schema.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, SmallInteger, String, func
from sqlalchemy.dialects.postgresql import ARRAY, ENUM, JSONB, NUMERIC, TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

TS = TIMESTAMP(timezone=True)
JOB_STATUSES = ("queued", "running", "waiting_external", "succeeded", "failed", "canceled", "aborted_budget")
JobStatusEnum = ENUM(*JOB_STATUSES, name="job_status", create_type=False)
PostTypeEnum = ENUM("image", "carousel", "reel", "video", name="post_type", create_type=False)
MediaKindEnum = ENUM("image", "video", "keyframe", "thumbnail", "audio", "profile_pic", name="media_kind", create_type=False)
MediaStatusEnum = ENUM("pending", "downloaded", "processed", "deleted", "failed", name="media_status", create_type=False)


def _created() -> Mapped[datetime]:
    return mapped_column(TS, server_default=func.now())


def _updated() -> Mapped[datetime]:
    return mapped_column(TS, default=func.now(), onupdate=func.now())


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    type: Mapped[str] = mapped_column(String)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(JobStatusEnum, default="queued")
    progress: Mapped[int] = mapped_column(SmallInteger, default=0)
    stage: Mapped[str | None] = mapped_column(String)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(String)
    error_trace: Mapped[str | None] = mapped_column(String)
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    apify_run_id: Mapped[str | None] = mapped_column(String)
    budget_cap_usd: Mapped[Decimal | None] = mapped_column(NUMERIC(10, 4))
    spent_usd: Mapped[Decimal] = mapped_column(NUMERIC(10, 5), default=Decimal(0))
    heartbeat_at: Mapped[datetime | None] = mapped_column(TS)
    started_at: Mapped[datetime | None] = mapped_column(TS)
    finished_at: Mapped[datetime | None] = mapped_column(TS)
    account_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("accounts.id"))
    lead_search_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String, unique=True)
    ig_id: Mapped[str | None] = mapped_column(String)
    full_name: Mapped[str | None] = mapped_column(String)
    bio: Mapped[str | None] = mapped_column(String)
    category: Mapped[str | None] = mapped_column(String)
    external_url: Mapped[str | None] = mapped_column(String)
    followers: Mapped[int | None] = mapped_column(Integer)
    following: Mapped[int | None] = mapped_column(Integer)
    posts_count: Mapped[int | None] = mapped_column(Integer)
    is_business: Mapped[bool | None] = mapped_column(Boolean)
    is_verified: Mapped[bool | None] = mapped_column(Boolean)
    is_private: Mapped[bool | None] = mapped_column(Boolean)
    email: Mapped[str | None] = mapped_column(String)
    phone: Mapped[str | None] = mapped_column(String)
    detected_region: Mapped[str | None] = mapped_column(String)
    detected_language: Mapped[str | None] = mapped_column(String)
    match_reasons: Mapped[list[str]] = mapped_column(JSONB, default=list)
    profile_pic_asset_id: Mapped[int | None] = mapped_column(BigInteger)
    is_seed: Mapped[bool] = mapped_column(Boolean, default=False)
    clinic_id: Mapped[int | None] = mapped_column(BigInteger)
    last_scraped_at: Mapped[datetime | None] = mapped_column(TS)
    last_enriched_at: Mapped[datetime | None] = mapped_column(TS)
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class Post(Base):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"))
    ig_post_id: Mapped[str] = mapped_column(String, unique=True)
    shortcode: Mapped[str | None] = mapped_column(String)
    type: Mapped[str] = mapped_column(PostTypeEnum)
    caption: Mapped[str | None] = mapped_column(String)
    posted_at: Mapped[datetime | None] = mapped_column(TS)
    likes: Mapped[int | None] = mapped_column(Integer)
    comments: Mapped[int | None] = mapped_column(Integer)
    views: Mapped[int | None] = mapped_column(Integer)
    saves: Mapped[int | None] = mapped_column(Integer)
    hashtags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    mentions: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    location_name: Mapped[str | None] = mapped_column(String)
    is_light: Mapped[bool] = mapped_column(Boolean, default=False)
    fetched_at: Mapped[datetime] = mapped_column(TS, default=func.now())
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    post_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("posts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(MediaKindEnum)
    slide_index: Mapped[int] = mapped_column(Integer, default=0)
    source_key: Mapped[str | None] = mapped_column(String)
    local_path: Mapped[str | None] = mapped_column(String)
    sha256: Mapped[str | None] = mapped_column(String)
    bytes: Mapped[int | None] = mapped_column(BigInteger)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    duration_s: Mapped[Decimal | None] = mapped_column(NUMERIC(10, 3))
    keyframe_ts_s: Mapped[Decimal | None] = mapped_column(NUMERIC(10, 3))
    transcript: Mapped[str | None] = mapped_column(String)
    transcript_lang: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(MediaStatusEnum, default="pending")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class ApiUsage(Base):
    __tablename__ = "api_usage"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    provider: Mapped[str] = mapped_column(String)
    operation: Mapped[str] = mapped_column(String)
    model: Mapped[str | None] = mapped_column(String)
    units: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    estimated_usd: Mapped[Decimal] = mapped_column(NUMERIC(10, 5), default=Decimal(0))
    actual_usd: Mapped[Decimal | None] = mapped_column(NUMERIC(10, 5))
    status: Mapped[str] = mapped_column(String, default="ok")
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created()


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    is_secret: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()
