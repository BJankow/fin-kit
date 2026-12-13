from pydantic import BaseModel, Field


class FollowChannel(BaseModel):
    """The channel to follow."""

    link: str = Field(..., max_length=500, description="Link to a YouTube channel, its @name or its ID.")
