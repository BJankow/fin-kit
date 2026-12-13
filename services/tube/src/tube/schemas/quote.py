from pydantic import BaseModel, Field


class Quote(BaseModel):
    """A quote found in the transcript."""

    text: str = Field(..., description="The creator's words.")
    timestamp_s: int = Field(..., description="Second of the video the quote starts at.")
