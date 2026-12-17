from pydantic import BaseModel, Field

from tube.enums import WaitingScope


class ProcessingStart(BaseModel):
    """Which waiting videos to process now, and how many."""

    limit: int | None = Field(
        default=None, ge=1, description="At most this many, newest first; null or left out for every video waiting."
    )
    scope: WaitingScope = Field(
        default=WaitingScope.ALL,
        description="`all`: never processed, on hold included. `new`: only those of the last week. `outdated`: those processed with an older form, again.",
    )
