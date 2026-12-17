from enum import StrEnum


class JobState(StrEnum):
    """Where a Windmill job stands."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELED = "canceled"
