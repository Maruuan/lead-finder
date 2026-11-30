"""accounts, posts, media_assets."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    false,
)
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import (
    AccountKind,
    Base,
    Jsonb,
    MediaKind,
    MediaStatus,
    PostType,
    Timestamps,
    UuidPk,
    pg_enum,
)


class Account(Timestamps, Base):
    """Every Instagram account the system knows: seed brands and leads."""

    __tablename__ = "accounts"
    __table_args__ = (
        Index("ix_accounts_region_signals", "region_signals", postgresql_using="gin"),
    )

    id: Mapped[UuidPk]
    username: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    ig_user_id: Mapped[str | None] = mapped_column(Text, unique=True)
    full_name: Mapped[str | None] = mapped_column(Text)
    bio: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)
    followers: Mapped[int | None] = mapped_column(Integer)
    following: Mapped[int | None] = mapped_column(Integer)
    posts_count: Mapped[int | None] = mapped_column(Integer)
    is_business: Mapped[bool | None] = mapped_column(Boolean)
    is_private: Mapped[bool | None] = mapped_column(Boolean)
    is_verified: Mapped[bool | None] = mapped_column(Boolean)
    email: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    external_url: Mapped[str | None] = mapped_column(Text)
    profile_pic_path: Mapped[str | None] = mapped_column(Text)
    detected_region: Mapped[str | None] = mapped_column(Text)
    detected_language: Mapped[str | None] = mapped_column(Text)
    region_signals: Mapped[Jsonb]
    kind: Mapped[AccountKind] = mapped_column(
        pg_enum(AccountKind, "account_kind"), nullable=False, index=True
    )
    last_scraped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_full_analysis_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_latest: Mapped[Jsonb]
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Post(Timestamps, Base):
    __tablename__ = "posts"
    __table_args__ = (Index("ix_posts_account_posted", "account_id", "posted_at"),)

    id: Mapped[UuidPk]
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    ig_post_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    shortcode: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    type: Mapped[PostType] = mapped_column(pg_enum(PostType, "post_type"), nullable=False)
    caption: Mapped[str | None] = mapped_column(Text)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # null = hidden or not provided by the source; never coerced to 0.
    likes: Mapped[int | None] = mapped_column(Integer)
    comments: Mapped[int | None] = mapped_column(Integer)
    views: Mapped[int | None] = mapped_column(BigInteger)
    saves: Mapped[int | None] = mapped_column(Integer)
    duration_s: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    hashtags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    mentions: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    location_name: Mapped[str | None] = mapped_column(Text)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    metrics_scraped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw: Mapped[dict[str, object] | None] = mapped_column(JSONB)


class MediaAsset(Timestamps, Base):
    __tablename__ = "media_assets"

    id: Mapped[UuidPk]
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    post_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[MediaKind] = mapped_column(pg_enum(MediaKind, "media_kind"), nullable=False)
    slide_index: Mapped[int | None] = mapped_column(Integer)
    frame_ms: Mapped[int | None] = mapped_column(Integer)
    actor_kv_key: Mapped[str | None] = mapped_column(Text)
    storage_path: Mapped[str | None] = mapped_column(Text)
    mime: Mapped[str | None] = mapped_column(Text)
    bytes: Mapped[int | None] = mapped_column(BigInteger)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str | None] = mapped_column(Text)
    status: Mapped[MediaStatus] = mapped_column(
        pg_enum(MediaStatus, "media_status"), nullable=False, server_default=MediaStatus.PENDING
    )
