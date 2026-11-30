"""prompt_versions, post_analyses, post_scores, reports."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import (
    Base,
    CreatedAt,
    Jsonb,
    ResultStatus,
    Timestamps,
    Usd,
    UuidPk,
    pg_enum,
)


class PromptVersion(CreatedAt, Base):
    """Exact prompt text behind every AI result, deduplicated by content hash."""

    __tablename__ = "prompt_versions"

    id: Mapped[UuidPk]
    name: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)


class PostAnalysis(Timestamps, Base):
    __tablename__ = "post_analyses"
    # Cache key: never re-analyze a post with the same prompt text and model.
    __table_args__ = (UniqueConstraint("post_id", "prompt_version_id", "model"),)

    id: Mapped[UuidPk]
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prompt_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prompt_versions.id", ondelete="RESTRICT"), nullable=False
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ResultStatus] = mapped_column(
        pg_enum(ResultStatus, "result_status"), nullable=False
    )
    result: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    transcript: Mapped[str | None] = mapped_column(Text)
    transcript_language: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Usd]


class PostScore(Base):
    __tablename__ = "post_scores"

    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    engagement_rate: Mapped[float | None] = mapped_column(Double)
    view_rate: Mapped[float | None] = mapped_column(Double)
    conversation_ratio: Mapped[float | None] = mapped_column(Double)
    engagement_norm: Mapped[float | None] = mapped_column(Double)
    view_norm: Mapped[float | None] = mapped_column(Double)
    conversation_norm: Mapped[float | None] = mapped_column(Double)
    composite_score: Mapped[float | None] = mapped_column(Double)
    is_maturing: Mapped[bool] = mapped_column(Boolean, nullable=False)
    weights_used: Mapped[Jsonb]
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Report(Timestamps, Base):
    __tablename__ = "reports"

    id: Mapped[UuidPk]
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[ResultStatus] = mapped_column(
        pg_enum(ResultStatus, "result_status"), nullable=False
    )
    prompt_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prompt_versions.id", ondelete="RESTRICT")
    )
    provider: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    aggregates: Mapped[Jsonb]
    result: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    pdf_path: Mapped[str | None] = mapped_column(Text)
    cost_usd: Mapped[Usd]
