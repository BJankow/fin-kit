from datetime import datetime

from pydantic import BaseModel, Field

from tube.schemas import TranscriptLine


class VideoRecord(BaseModel):
    """A stored video."""

    id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="Title of the video.")
    creator_id: str = Field(..., description="YouTube channel ID.")
    creator_name: str = Field(..., description="Name of the channel.")
    published_at: datetime = Field(..., description="When it was published.")
    transcript: list[TranscriptLine] | None = Field(..., description="Caption lines. Null until downloaded.")
