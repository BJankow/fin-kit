from datetime import datetime

from pydantic import BaseModel, Field


class NewVideo(BaseModel):
    """A video to store."""

    id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="Title of the video.")
    published_at: datetime = Field(..., description="When it was published.")
