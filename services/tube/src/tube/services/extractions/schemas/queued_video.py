from datetime import datetime

from pydantic import BaseModel, Field


class QueuedVideo(BaseModel):
    """A video in the queue to be processed."""

    id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="Title of the video.")
    creator_id: str = Field(..., description="YouTube channel ID.")
    creator_name: str = Field(..., description="Name of the channel.")
    published_at: datetime = Field(..., description="When it was published.")
    is_claimed: bool = Field(..., description="Whether a job holds it now, processing it.")
    is_new: bool = Field(..., description="Published in the last week, so processed on schedule; else on hold.")
