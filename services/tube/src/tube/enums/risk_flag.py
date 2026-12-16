from enum import StrEnum


class RiskFlag(StrEnum):
    """A reason to weigh a company's opinions with care, found in the data, not said in a video."""

    ONE_VOICE = "one_voice"
    PAYS_CREATOR = "pays_creator"
    BIG_SWINGS = "big_swings"
