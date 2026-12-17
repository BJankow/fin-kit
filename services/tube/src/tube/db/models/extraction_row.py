from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Identity, Index, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ExtractionRow(Base):
    """One reading of a video by the LLM, and the version that produced it. Never overwritten."""

    __tablename__ = "extractions"
    __table_args__ = (
        Index("one_current_extraction_per_video", "video_id", unique=True, postgresql_where=text("is_current")),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str]
    is_current: Mapped[bool]
    provider: Mapped[str] = mapped_column(comment="Who ran the model: claude, openai, ...")
    model_requested: Mapped[str]
    model_returned: Mapped[str | None]
    git_commit: Mapped[str]
    has_uncommitted_changes: Mapped[bool]
    fingerprint: Mapped[str] = mapped_column(comment="Hash of the instructions, JSON fields, model and its settings")
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    error: Mapped[str | None]
    duration_ms: Mapped[int | None] = mapped_column(
        comment="How long the model took to read the video; null when unknown, as before it was recorded"
    )
    job_id: Mapped[str | None] = mapped_column(
        index=True, comment="Windmill run that saved the reading; null when unknown, as before it was recorded"
    )
    quotes_total: Mapped[int]
    rejected_quotes: Mapped[list[str]] = mapped_column(JSONB, comment="Quotes not found in the transcript")
