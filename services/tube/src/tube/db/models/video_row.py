from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class VideoRow(Base):
    """A video and its transcript."""

    __tablename__ = "videos"

    id: Mapped[str] = mapped_column(primary_key=True, comment="YouTube video ID")
    creator_id: Mapped[str] = mapped_column(ForeignKey("creators.id"), index=True)
    title: Mapped[str]
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    found_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    transcript: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB(none_as_null=True), comment="Caption lines; null until downloaded"
    )
    claimed_by: Mapped[str | None] = mapped_column(comment="Windmill job processing the video now; null when none")
    claimed_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="When the claim lapses, so a crashed job frees its video"
    )
