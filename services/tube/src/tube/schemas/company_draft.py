import re

from pydantic import BaseModel, Field, field_validator

from tube.enums import Action, Answer, Conviction, HoldingPeriod, Stance

from .risk_draft import RiskDraft

# Yahoo Finance's symbols, checked there: BRK-B, PKO.WA, GC=F, EURUSD=X, ^GSPC, 0700.HK, M&M.NS and
# BAJAJ-AUTO.NS (13 long). Anchored, as the model server's grammar requires
TICKER_PATTERN = r"^\^?[A-Z0-9][A-Z0-9.=&-]{0,19}$"


class CompanyDraft(BaseModel):
    """A company as the LLM returns it. Evidence comes first, the judgement last."""

    name_as_heard: str = Field(
        ...,
        description=(
            "The name exactly as the transcript first spells it, misspellings included: automatic captions often "
            "mishear names."
        ),
    )
    name: str = Field(
        ...,
        description=(
            "The official name of the company, fund or cryptocurrency, in its base form, as it is listed on a stock "
            "exchange. Repair the spelling of name_as_heard; when unsure, write the most likely name: stock market "
            "data checks it later."
        ),
    )
    ticker: str | None = Field(
        ...,
        pattern=TICKER_PATTERN,
        description=(
            "Yahoo Finance symbol, such as AAPL, PKO.WA (Warsaw) or VWCE.DE (Xetra). Null when not certain: "
            "the JSON value null, never a placeholder such as N/A, NONE or UNKNOWN."
        ),
    )
    quotes: list[str] = Field(
        ...,
        description=(
            "2 to 5 quotes that matter most for judging what the creator thinks and does. "
            "Each is copied exactly, 4 to 30 words in one piece."
        ),
    )
    key_points: list[str] = Field(
        ..., description="The most important facts and expectations said about it, one per item, at most 5."
    )
    risks: list[RiskDraft] = Field(..., description="Risks the creator names for it. Empty when none is named.")
    owns_it: Answer = Field(
        ...,
        description="yes: the creator says they hold or just bought it. no: they say they do not. unclear: not said.",
    )
    paid_by_company: Answer = Field(
        ...,
        description=(
            "yes: the creator calls the company a partner or sponsor of the video or channel. "
            "unclear: another joint activity is mentioned. no: nothing of the kind is said."
        ),
    )
    action: Action = Field(
        ...,
        description=(
            "What the creator says they do. buying: bought recently or is buying. holding: keeps it without buying. "
            "selling: sold or is reducing. watching: considers it. none: does nothing with it. unclear: not said."
        ),
    )
    holding_period: HoldingPeriod = Field(
        ...,
        description="short: weeks. medium: months. long: years. not_stated: the creator does not say it for this one.",
    )
    summary: str = Field(
        ..., description="What the creator thinks of it and why, in one or two sentences, based on the fields above."
    )
    conviction: Conviction = Field(
        ...,
        description=(
            "How strongly the creator speaks, for or against. passing: a brief mention. moderate: a clear opinion. "
            "strong: an emphatic opinion backed by reasons. unclear: cannot be told."
        ),
    )
    stance: Stance = Field(
        ...,
        description=(
            "Follows from the fields above. bullish: expects it to do well. bearish: expects it to do badly. "
            "neutral: balanced or waiting. unclear: cannot be told."
        ),
    )

    @field_validator("ticker", mode="before")
    @classmethod
    def _drop_filler_ticker(cls, ticker: object) -> object:
        """Turn a ticker no listing can have into none, so the rest of the reading is kept.

        :param ticker: the ticker as the reader wrote it.
        :returns: it in upper case, or None when it cannot be a symbol, such as "N/A" or "NOT_STATED".
        """
        if not isinstance(ticker, str):
            return ticker
        ticker = ticker.strip().upper()
        return ticker if re.fullmatch(TICKER_PATTERN, ticker) else None
