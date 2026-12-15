from datetime import datetime

from pydantic import BaseModel, Field

from tube.enums import Stance

from .stance_count import StanceCount


class CompanyRecord(BaseModel):
    """One company across every current result that mentions it."""

    key: str = Field(..., description="Ticker, or lower-case name when there is none.")
    name: str = Field(..., description="Its name in the newest video.")
    ticker: str | None = Field(..., description="Its ticker in the newest video. Null when not known.")
    summary: str = Field(..., description="What the newest video says about it.")
    videos: int = Field(..., description="Videos that mention it.")
    creators: int = Field(..., description="Channels that mention it.")
    last_mentioned_at: datetime = Field(..., description="When the newest of those videos was published.")
    stances: dict[Stance, StanceCount] = Field(
        ..., description="How many videos, from how many channels, take each view; views nobody took are left out."
    )

    @property
    def balance(self) -> int:
        """Net view, for listing the best opinions first.

        :returns: bullish videos minus bearish ones.
        """
        bullish, bearish = self.stances.get(Stance.BULLISH), self.stances.get(Stance.BEARISH)
        return (bullish.videos if bullish else 0) - (bearish.videos if bearish else 0)
