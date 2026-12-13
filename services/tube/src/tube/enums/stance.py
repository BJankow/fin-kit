from enum import StrEnum


class Stance(StrEnum):
    """The creator's view of the stock."""

    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"
    UNCLEAR = "unclear"
