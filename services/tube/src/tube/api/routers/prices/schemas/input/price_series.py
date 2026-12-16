from pydantic import BaseModel, Field

from tube.repositories.prices import DailyPrice


class PriceSeries(BaseModel):
    """A listing's prices, as a fetcher sends them."""

    source: str = Field(..., description="Where they came from, such as yahoo_finance.")
    prices: list[DailyPrice] = Field(..., description="One per trading day.")
