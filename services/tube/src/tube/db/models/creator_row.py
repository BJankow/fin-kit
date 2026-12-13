from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class CreatorRow(Base):
    """A followed YouTube channel."""

    __tablename__ = "creators"

    id: Mapped[str] = mapped_column(primary_key=True, comment="YouTube channel ID")
    name: Mapped[str]
