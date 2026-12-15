from pydantic import BaseModel, Field

from tube.enums import ProfileStatus


class CompanyProfile(BaseModel):
    """What stock market data says about a company, as a fetcher such as Windmill's sends it."""

    status: ProfileStatus = Field(..., description="found, or not_found when no listing matched the company.")
    symbol: str | None = Field(..., description="Ticker the stock data uses, such as SNT.WA. Null when not found.")
    name: str | None = Field(..., description="The company's registered name. Null when not found.")
    exchange: str | None = Field(..., description="Exchange of the listing, such as WSE. Null when not known.")
    sector: str | None = Field(..., description="Sector, such as Healthcare. Null when not known.")
    industry: str | None = Field(..., description="Industry, such as Medical Devices. Null when not known.")
    description: str | None = Field(..., description="What the company does, in its own words. Null when not known.")
    currency: str | None = Field(..., description="Currency of the market value. Null when not known.")
    market_cap: int | None = Field(..., description="Market value, in its currency. Null when not known.")
    beta: float | None = Field(
        ..., description="How strongly the price swings with the whole market; 1 is as much. Null when not known."
    )
    trailing_pe: float | None = Field(
        ..., description="Price divided by the last year's earnings per share. Null when not known or no earnings."
    )
    source: str = Field(..., description="Where the data came from, such as yahoo_finance.")
