from pydantic import BaseModel, Field

from tube.repositories.extractions import ReaderActivity
from tube.services.extractions import WaitingCount

from .local_server import LocalServer


class ProcessingStatus(BaseModel):
    """The processing step at a glance: what waits, who processes it, and whether the local server runs."""

    waiting: WaitingCount = Field(..., description="Videos waiting to be processed.")
    readers: list[ReaderActivity] = Field(
        ...,
        description="Every reader that ever processed a video, the most recently active first; counts cover the last 24 hours.",
    )
    local_server: LocalServer = Field(..., description="LM Studio's server, which local readers need.")
