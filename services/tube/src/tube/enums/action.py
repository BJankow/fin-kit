from enum import StrEnum


class Action(StrEnum):
    """What the creator says they do with the stock."""

    BUYING = "buying"
    HOLDING = "holding"
    SELLING = "selling"
    WATCHING = "watching"
    NONE = "none"
    UNCLEAR = "unclear"
