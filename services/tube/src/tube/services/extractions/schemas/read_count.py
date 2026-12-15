from pydantic import BaseModel, Field


class ReadCount(BaseModel):
    """How many videos one pass over the waiting ones read."""

    read: int = Field(..., description="Videos read and saved.")
    failed: int = Field(..., description="Videos the LLM gave no usable answer for; saved as failures.")
