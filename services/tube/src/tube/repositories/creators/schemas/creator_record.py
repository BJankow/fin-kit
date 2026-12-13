from pydantic import BaseModel, Field


class CreatorRecord(BaseModel):
    """A stored YouTube channel."""

    id: str = Field(..., description="YouTube channel ID.")
    name: str = Field(..., description="Name of the channel.")
