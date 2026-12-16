from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class CreatorRow(Base):
    """A YouTube channel, followed now or before."""

    __tablename__ = "creators"

    id: Mapped[str] = mapped_column(primary_key=True, comment="YouTube channel ID")
    name: Mapped[str]
    is_followed: Mapped[bool] = mapped_column(comment="False once removed; its videos and results stay")
    icon_url: Mapped[str | None] = mapped_column(comment="The channel's picture on YouTube; null until fetched")
    icon_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="When icon_url was last looked up; it changes when the channel changes it"
    )
