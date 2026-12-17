from pydantic import BaseModel, Field


class ClaimedVideo(BaseModel):
    """A video a job holds now."""

    id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="The video's title.")
    claimed_by: str = Field(..., description="The Windmill run holding it.")
