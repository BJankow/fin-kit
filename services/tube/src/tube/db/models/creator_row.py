from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class CreatorRow(Base):
    """A YouTube channel, followed now or before."""

    __tablename__ = "creators"

    id: Mapped[str] = mapped_column(primary_key=True, comment="YouTube channel ID")
    name: Mapped[str]
    is_followed: Mapped[bool] = mapped_column(comment="False once removed; its videos and results stay")
