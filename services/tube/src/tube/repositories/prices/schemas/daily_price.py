from datetime import date

from pydantic import BaseModel, Field


class DailyPrice(BaseModel):
    """A listing's closing price on one trading day."""

    day: date = Field(..., description="Trading day, in the exchange's own time zone.")
    close: float = Field(..., gt=0, description="Closing price as traded, in the listing's currency.")
    adjusted_close: float = Field(
        ..., gt=0, description="Closing price adjusted for splits and dividends, for measuring returns."
    )
