from pydantic import BaseModel, Field

from tube.repositories.extractions import ReaderActivity
from tube.services.extractions import QueuedVideo, WaitingCount

from .current_run import CurrentRun
from .local_server import LocalServer


class ProcessingStatus(BaseModel):
    """The processing step at a glance: what waits, who processes it, and whether the local server runs."""

    waiting: WaitingCount = Field(..., description="How many videos wait to be processed.")
    outdated: int = Field(..., description="Videos processed with an older form, read again only when asked.")
    current_run: CurrentRun | None = Field(
        ..., description="The run going or due now; None when there is none or Windmill does not answer."
    )
    queue: list[QueuedVideo] = Field(
        ..., description="The videos waiting, newest first, the order processing takes them in."
    )
    readers: list[ReaderActivity] = Field(
        ...,
        description="Every reader that ever processed a video, the most recently active first; counts cover the last 24 hours.",
    )
    local_server: LocalServer = Field(..., description="LM Studio's server, which local readers need.")
