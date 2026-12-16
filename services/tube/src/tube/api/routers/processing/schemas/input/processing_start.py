from pydantic import BaseModel, Field


class ProcessingStart(BaseModel):
    """How many waiting videos to process now."""

    limit: int | None = Field(
        default=None, ge=1, description="At most this many, newest first; null or left out for every video waiting."
    )
