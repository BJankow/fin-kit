from pydantic import BaseModel, Field


class StanceCount(BaseModel):
    """How often one view of a company was taken, and by how many channels."""

    videos: int = Field(..., description="Videos whose current result takes this view.")
    creators: int = Field(..., description="Channels those videos come from.")
