from datetime import datetime

from pydantic import BaseModel, Field


class UnprocessedVideo(BaseModel):
    """A video waiting to be processed, without its transcript."""

    id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="Title of the video.")
    creator_id: str = Field(..., description="YouTube channel ID.")
    creator_name: str = Field(..., description="Name of the channel.")
    published_at: datetime = Field(..., description="When it was published.")
    is_claimed: bool = Field(..., description="Whether a job holds it now, processing it.")
