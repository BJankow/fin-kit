from datetime import date, datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class PriceRow(Base):
    """A listing's closing price on one trading day, as stock market data gives it."""

    __tablename__ = "prices"

    symbol: Mapped[str] = mapped_column(primary_key=True, comment="Ticker the stock data uses, such as SNT.WA")
    day: Mapped[date] = mapped_column(primary_key=True, comment="Trading day, in the exchange's own time zone")
    close: Mapped[float] = mapped_column(comment="Closing price as traded, in the listing's currency")
    adjusted_close: Mapped[float] = mapped_column(
        comment="Closing price adjusted for splits and dividends paid up to fetched_at, for measuring returns"
    )
    source: Mapped[str] = mapped_column(comment="Where the data came from, such as yahoo_finance")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
