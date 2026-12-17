from enum import StrEnum


class WaitingScope(StrEnum):
    """Which of the videos waiting to be processed a reader takes."""

    # published in the last week: processed on schedule, as they come
    NEW = "new"
    # older ones too, on hold until someone asks, so a backlog never runs the model by itself
    ALL = "all"
    # processed before, with an older form; read again only when someone asks
    OUTDATED = "outdated"
