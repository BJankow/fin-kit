from enum import StrEnum


class CompanyOrder(StrEnum):
    """How the Companies tab sorts its list."""

    VIDEOS = "videos"
    BALANCE = "balance"
    LATEST = "latest"
    NAME = "name"
