from pydantic import BaseModel, Field

from tube.repositories.extractions import ReaderActivity
from tube.services.extractions import QueuedVideo, WaitingCount

from .local_server import LocalServer


class ProcessingStatus(BaseModel):
    """The processing step at a glance: what waits, who processes it, and whether the local server runs."""

    waiting: WaitingCount = Field(..., description="How many videos wait to be processed.")
    queue: list[QueuedVideo] = Field(
        ..., description="The videos waiting, newest first, the order processing takes them in."
    )
    readers: list[ReaderActivity] = Field(
        ...,
        description="Every reader that ever processed a video, the most recently active first; counts cover the last 24 hours.",
    )
    local_server: LocalServer = Field(..., description="LM Studio's server, which local readers need.")
