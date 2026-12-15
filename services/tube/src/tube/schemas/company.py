from pydantic import BaseModel, Field

from tube.enums import Action, Answer, Conviction, HoldingPeriod, Stance

from .quote import Quote
from .risk import Risk


class Company(BaseModel):
    """What one video says about one company, fund or cryptocurrency."""

    name_as_heard: str | None = Field(
        default=None, description="Its name as the transcript spells it. Null in results read before it was asked."
    )
    name: str = Field(..., description="Its official name, as the reader repaired it.")
    ticker: str | None = Field(..., description="Yahoo Finance symbol. Null when not known.")
    quotes: list[Quote] = Field(..., description="Quotes the rest rests on; never empty.")
    key_points: list[str] = Field(..., description="What was said, one fact each.")
    risks: list[Risk] = Field(..., description="Risks the creator names.")
    owns_it: Answer = Field(..., description="Whether the creator owns it.")
    paid_by_company: Answer = Field(..., description="Whether the company pays the creator.")
    action: Action = Field(..., description="What the creator does with it.")
    holding_period: HoldingPeriod = Field(..., description="How long the creator means to hold it.")
    summary: str = Field(..., description="Summary in one or two sentences.")
    conviction: Conviction = Field(..., description="How strongly the creator speaks.")
    stance: Stance = Field(..., description="The creator's view.")

    @property
    def key(self) -> str:
        """Name the same company has in every video.

        :returns: the ticker, or the lower-case name when there is none.
        """
        return self.ticker.upper() if self.ticker else self.name.casefold()

    @property
    def prominence(self) -> tuple[bool, int, int]:
        """How much the video is about this company, for listing the main ones first.

        :returns: whether the creator has an opinion, then how strongly they speak, then how many
            quotes back it; higher is more.
        """
        return self.stance in _OPINIONS, _CONVICTION_RANK[self.conviction], len(self.quotes)


# neutral is no opinion: a strongly worded neutral company tells less than a bullish mention
_OPINIONS = {Stance.BULLISH, Stance.BEARISH}

# unclear above passing: "passing" says it was only mentioned, "unclear" does not say that
_CONVICTION_RANK = {Conviction.STRONG: 3, Conviction.MODERATE: 2, Conviction.UNCLEAR: 1, Conviction.PASSING: 0}
