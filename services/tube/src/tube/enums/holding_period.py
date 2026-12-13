from enum import StrEnum


class HoldingPeriod(StrEnum):
    """How long the creator means to hold: weeks, months or years."""

    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"
    NOT_STATED = "not_stated"
