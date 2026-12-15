from datetime import datetime

from sqlalchemy import BigInteger, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class CompanyProfileRow(Base):
    """What stock market data says about a company the videos mention. Replaced at each fetch."""

    __tablename__ = "company_profiles"

    company_key: Mapped[str] = mapped_column(primary_key=True, comment="Key of the company in mentions")
    status: Mapped[str] = mapped_column(comment="found, or not_found when no listing matched")
    symbol: Mapped[str | None] = mapped_column(comment="Ticker the stock data uses, such as SNT.WA")
    name: Mapped[str | None]
    exchange: Mapped[str | None]
    sector: Mapped[str | None]
    industry: Mapped[str | None]
    description: Mapped[str | None]
    currency: Mapped[str | None]
    market_cap: Mapped[int | None] = mapped_column(BigInteger)
    beta: Mapped[float | None]
    trailing_pe: Mapped[float | None]
    source: Mapped[str] = mapped_column(comment="Where the data came from, such as yahoo_finance")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
