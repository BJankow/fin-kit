from pydantic import BaseModel, Field


class ConfirmedSpelling(BaseModel):
    """A spelling of a company that a stock listing confirmed."""

    key: str = Field(..., description="Key of the company in mentions: the spelling, in lower case.")
    symbol: str = Field(..., description="Ticker of the listing that confirmed it, such as CBF.WA.")
