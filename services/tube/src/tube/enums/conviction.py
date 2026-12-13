from enum import StrEnum


class Conviction(StrEnum):
    """How strongly the creator speaks, for or against."""

    PASSING = "passing"
    MODERATE = "moderate"
    STRONG = "strong"
    UNCLEAR = "unclear"
