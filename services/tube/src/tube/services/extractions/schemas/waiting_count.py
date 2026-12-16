from pydantic import BaseModel, Field


class WaitingCount(BaseModel):
    """How many videos wait to be processed."""

    new: int = Field(..., description="Published in the last week; processed on schedule.")
    on_hold: int = Field(..., description="Published before; processed only when someone asks.")
