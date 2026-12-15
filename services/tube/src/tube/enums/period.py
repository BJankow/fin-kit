from datetime import timedelta
from enum import StrEnum


class Period(StrEnum):
    """How far back the Companies tab counts videos."""

    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"
    ALL = "all"

    @property
    def length(self) -> timedelta | None:
        """How long the period is.

        :returns: its length, or None for all time.
        """
        return _LENGTHS[self]


_LENGTHS = {
    Period.MONTH: timedelta(days=30),
    Period.QUARTER: timedelta(days=91),
    Period.YEAR: timedelta(days=365),
    Period.ALL: None,
}
