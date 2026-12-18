from datetime import datetime

from pydantic import BaseModel, Field

from tube.enums import ExtractionStatus

from .error_message import error_message


class Reading(BaseModel):
    """One video a reader read, or tried to."""

    video_id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="The video's title.")
    status: ExtractionStatus = Field(..., description="How reading it ended.")
    read_at: datetime = Field(..., description="When the reading was saved.")
    duration_ms: int | None = Field(..., description="How long the model took; null when unknown.")
    error: str | None = Field(..., description="What went wrong. Null when it was read.")
    read_again_at: datetime | None = Field(
        ..., description="When a later reading of the video, by any reader, worked; null when none did."
    )

    @property
    def error_message(self) -> str | None:
        """The error in a few words.

        :returns: Windmill's message when it stored the error, else the error as stored; None when it was read.
        """
        return error_message(self.error)
