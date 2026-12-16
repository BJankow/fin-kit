from datetime import date

from pydantic import BaseModel, Field


class PriceToFetch(BaseModel):
    """A listing whose daily prices are missing, from a day on."""

    symbol: str = Field(..., description="Ticker the stock data uses, such as SNT.WA.")
    since: date = Field(..., description="The first day to fetch; every trading day from it up to today is wanted.")
