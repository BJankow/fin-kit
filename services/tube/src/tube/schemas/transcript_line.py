from pydantic import BaseModel, Field


class TranscriptLine(BaseModel):
    """One caption line."""

    start_s: float = Field(..., description="Second of the video the line starts at.")
    text: str = Field(..., description="Text of the line.")
