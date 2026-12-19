from sqlalchemy import ForeignKey, Identity
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class MentionRow(Base):
    """One company in one extraction, copied from its JSON so it can be searched and joined."""

    __tablename__ = "mentions"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    extraction_id: Mapped[int] = mapped_column(ForeignKey("extractions.id", ondelete="CASCADE"), index=True)
    company_key: Mapped[str] = mapped_column(
        index=True, comment="Lower-case name; spellings of one company join through the listing that confirms each"
    )
    name: Mapped[str]
    ticker: Mapped[str | None]
    stance: Mapped[str]
    conviction: Mapped[str]
    action: Mapped[str]
    holding_period: Mapped[str]
    owns_it: Mapped[str]
    paid_by_company: Mapped[str]
    summary: Mapped[str]
