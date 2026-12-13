from datetime import datetime

from pydantic import BaseModel, Field

from tube.schemas import Company


class MentionRecord(BaseModel):
    """What one video says about a company."""

    video_id: str = Field(..., description="YouTube video ID.")
    video_title: str = Field(..., description="Title of the video.")
    creator_name: str = Field(..., description="Name of the channel.")
    published_at: datetime = Field(..., description="When the video was published.")
    company: Company = Field(..., description="What was said.")
