from enum import StrEnum


class ReadingState(StrEnum):
    """Where one video of a processing run stands."""

    DONE = "done"
    FAILED = "failed"
    READING = "reading"
    # its reader step waits for the graphics card, which another run's reader holds
    WAITING = "waiting"
    # claimed, its reader step not yet queued or already over: between steps
    CLAIMED = "claimed"
