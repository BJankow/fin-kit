from datetime import date

from pydantic import BaseModel, Field


class WaitingVideo(BaseModel):
    """A video waiting to be read, with what the reader needs."""

    id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="Title of the video.")
    creator_name: str = Field(..., description="Name of the channel.")
    published_on: date = Field(..., description="Day it was published.")
    transcript: str = Field(..., description="Whole transcript, without timestamps.")
