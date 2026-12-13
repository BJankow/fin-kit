from enum import StrEnum


class ExtractionStatus(StrEnum):
    """How reading a video ended."""

    DONE = "done"
    FAILED = "failed"
