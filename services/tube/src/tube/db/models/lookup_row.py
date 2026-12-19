from datetime import datetime
from typing import Any

from sqlalchemy import DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class LookupRow(Base):
    """A public service's answer to one question, kept so the company check does not ask it again soon."""

    __tablename__ = "lookups"

    source: Mapped[str] = mapped_column(primary_key=True, comment="Who was asked, such as wikidata_listings")
    query: Mapped[str] = mapped_column(primary_key=True, comment="What was asked, such as a company's name")
    answer: Mapped[Any] = mapped_column(JSONB, nullable=False, comment="What it answered, as the asker reads it")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
