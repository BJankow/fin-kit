from enum import StrEnum


class ProfileStatus(StrEnum):
    """Whether stock market data confirmed a company."""

    FOUND = "found"
    NOT_FOUND = "not_found"
