from datetime import datetime

from pydantic import BaseModel, Field

from tube.enums import ProfileStatus, Stance
from tube.repositories.company_profiles import CompanyProfileRecord

from .opinion_record import OpinionRecord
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
    opinions: list[OpinionRecord] = Field(
        ..., description="Each video's view of it, the strongest first, then the newest. Empty until attached."
    )

    profile: CompanyProfileRecord | None = Field(
        ..., description="What stock market data says about it. Null until fetched."
    )

    @property
    def is_checked(self) -> bool:
        """Say whether stock market data confirmed the company.

        :returns: True when a listing matched it.
        """
        return self.profile is not None and self.profile.status == ProfileStatus.FOUND

    @property
    def shown_name(self) -> str:
        """Name to show: the listing's once confirmed, else as the creator said it.

        :returns: the name.
        """
        return self.profile.name if self.is_checked and self.profile and self.profile.name else self.name

    @property
    def shown_ticker(self) -> str | None:
        """Ticker to show: the listing's once confirmed, else a reader's guess.

        :returns: the ticker, or None when there is none.
        """
        return self.profile.symbol if self.is_checked and self.profile else self.ticker

    @property
    def balance(self) -> int:
        """Net view, for listing the best opinions first.

        :returns: bullish videos minus bearish ones.
        """
        bullish, bearish = self.stances.get(Stance.BULLISH), self.stances.get(Stance.BEARISH)
        return (bullish.videos if bullish else 0) - (bearish.videos if bearish else 0)
