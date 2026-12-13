from datetime import datetime

from pydantic import BaseModel, Field


class FeedVideo(BaseModel):
    """A video listed in a channel's feed."""

    id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="Title of the video.")
    published_at: datetime = Field(..., description="When it was published.")
