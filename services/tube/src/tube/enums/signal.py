from enum import StrEnum


class Signal(StrEnum):
    """Something about a company worth a look, computed from opinions and prices."""

    CHEAPER_THAN_PRAISED = "cheaper_than_praised"
    OPINION_TURNING = "opinion_turning"
    RAN_UP_SINCE_PRAISED = "ran_up_since_praised"
