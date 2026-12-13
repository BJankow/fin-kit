from datetime import date

from pydantic import BaseModel, Field


class VideoText(BaseModel):
    """What the LLM gets to read."""

    title: str = Field(..., description="Title of the video.")
    creator_name: str = Field(..., description="Name of the channel.")
    published_on: date = Field(..., description="Day it was published.")
    transcript: str = Field(..., description="Whole transcript, without timestamps.")
