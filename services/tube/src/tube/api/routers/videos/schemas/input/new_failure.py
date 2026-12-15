from pydantic import BaseModel, Field

from tube.services.extractions import Reader


class NewFailure(BaseModel):
    """A reading that gave no usable answer."""

    reader: Reader = Field(..., description="Who tried to read the video.")
    error: str = Field(..., description="What went wrong.")
