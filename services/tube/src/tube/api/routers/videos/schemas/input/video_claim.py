from pydantic import BaseModel, Field

from tube.enums import WaitingScope


class VideoClaim(BaseModel):
    """A job asking for the next video to read, held for it until its reading is saved."""

    job_id: str = Field(..., description="Windmill's ID of the job that reads it.")
    fingerprint: str = Field(..., description="Version of the reader. Videos it failed on too often are left out.")
    scope: WaitingScope = Field(
        default=WaitingScope.ALL,
        description="`new`: only videos of the last week. `all`: those on hold too. `outdated`: those processed with an older form.",
    )
    video_id: str | None = Field(
        default=None, description="This one video, read before or not, in place of the next waiting one."
    )
