from pydantic import BaseModel, Field

from tube.enums import ReadingState


class JobVideo(BaseModel):
    """One video a processing run took."""

    video_id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="The video's title.")
    state: ReadingState = Field(..., description="Where it stands in the run.")
    duration_ms: int | None = Field(..., description="How long the model took; null until read, or when unknown.")
    error_message: str | None = Field(..., description="Why reading it failed; null unless it did.")
