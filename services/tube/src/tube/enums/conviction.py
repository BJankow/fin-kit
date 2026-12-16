from enum import StrEnum


class Conviction(StrEnum):
    """How strongly the creator speaks, for or against."""

    PASSING = "passing"
    MODERATE = "moderate"
    STRONG = "strong"
    UNCLEAR = "unclear"

    @property
    def rank(self) -> int:
        """How strong it is, for listing the strongest first.

        :returns: higher is stronger.
        """
        return _RANK[self]


# unclear above passing: "passing" says it was only mentioned, "unclear" does not say that
_RANK = {Conviction.STRONG: 3, Conviction.MODERATE: 2, Conviction.UNCLEAR: 1, Conviction.PASSING: 0}
