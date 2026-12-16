from datetime import datetime

from pydantic import BaseModel, Field


class CreatorSummary(BaseModel):
    """A stored YouTube channel with numbers about its videos."""

    id: str = Field(..., description="YouTube channel ID.")
    name: str = Field(..., description="Name of the channel.")
    icon_url: str | None = Field(..., description="The channel's picture on YouTube; null until fetched.")
    is_followed: bool = Field(..., description="False once removed; its videos and results stay.")
    videos: int = Field(..., description="How many of its videos are stored.")
    processed: int = Field(..., description="How many of them a reader has processed.")
    first_published_at: datetime | None = Field(..., description="When its oldest stored video was published.")
    last_published_at: datetime | None = Field(..., description="When its newest stored video was published.")
    average_watch_score: float | None = Field(
        ..., description="Average watch score of its videos' current results. Null when none was read."
    )
