from pydantic import BaseModel, Field

from .queued_video import QueuedVideo


class WaitingCount(BaseModel):
    """How many videos wait to be processed."""

    new: int = Field(..., description="Published in the last week; processed on schedule.")
    on_hold: int = Field(..., description="Published before; processed only when someone asks.")

    @classmethod
    def of(cls, queue: list[QueuedVideo]) -> "WaitingCount":
        """Count a queue.

        :param queue: the videos waiting.
        :returns: how many are new and how many on hold.
        """
        new = sum(queued_video.is_new for queued_video in queue)
        return cls(new=new, on_hold=len(queue) - new)
