from datetime import date, datetime

from pydantic import BaseModel, Field


class PriceSpan(BaseModel):
    """Which days of a confirmed listing's prices are stored, and since when the videos talk about it."""

    symbol: str = Field(..., description="Ticker the stock data uses, such as SNT.WA.")
    first_mentioned_at: datetime = Field(..., description="When the oldest video that mentions it was published.")
    first_day: date | None = Field(..., description="The oldest day stored. Null when none is.")
    last_day: date | None = Field(..., description="The newest day stored. Null when none is.")
