from enum import StrEnum


class Answer(StrEnum):
    """Answer to a yes or no question about the video."""

    YES = "yes"
    NO = "no"
    UNCLEAR = "unclear"
