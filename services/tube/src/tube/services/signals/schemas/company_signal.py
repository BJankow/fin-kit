from datetime import date

from pydantic import BaseModel, Field

from tube.enums import HoldingPeriod, RiskFlag, Signal, Stance
from tube.repositories.extractions import CompanyRecord
from tube.repositories.prices import DailyPrice


class CompanySignal(BaseModel):
    """A company with its opinions set against its price, and what that is worth a look for."""

    company: CompanyRecord = Field(..., description="The company, its listing and each video's view of it.")
    prices: list[DailyPrice] = Field(
        ..., description="Its daily prices from a week before its first opinion counted; empty until fetched."
    )
    call_prices: dict[str, DailyPrice] = Field(
        ..., description="By video ID: the last close on or before the video's day; videos with none are left out."
    )
    marks: dict[date, Stance] = Field(
        ..., description="The trading days of its opinions' prices, each with the view taken; the strongest on a tie."
    )
    praised_price: float | None = Field(
        ...,
        description="The average adjusted close on the days of its bullish videos. Null without a bullish video with "
        "a price.",
    )
    newest_score: int | None = Field(
        ..., description="The newest video's view as a score: bullish 1, neutral 0, bearish -1. Null without a video."
    )
    older_score: float | None = Field(
        ..., description="The average score of the videos before the newest. Null with fewer than two videos."
    )
    change_since_praised: float | None = Field(
        ...,
        description="The newest close against the average close at its bullish videos, as a fraction, from prices "
        "adjusted for splits and dividends. Null without a bullish video with a price.",
    )
    signals: list[Signal] = Field(..., description="What it is worth a look for; empty when nothing stands out.")
    horizon: HoldingPeriod | None = Field(
        ..., description="The holding period said most often with an opinion. Null when none was said."
    )
    flags: list[RiskFlag] = Field(..., description="Reasons in the data to weigh its opinions with care.")

    @property
    def latest_price(self) -> DailyPrice | None:
        """The newest close.

        :returns: it, or None before any price is fetched.
        """
        return self.prices[-1] if self.prices else None
