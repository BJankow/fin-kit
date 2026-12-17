from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class FlowRun(BaseModel):
    """A flow's run that is going or due now, and how far its loop over items got."""

    job_id: str = Field(..., description="Windmill's job ID of the run.")
    args: dict[str, Any] = Field(..., description="The flow's inputs by name.")
    started_at: datetime | None = Field(..., description="When a worker took it; None while it waits for one.")
    loop_done: int = Field(..., description="Items the flow's loop finished.")
    loop_total: int | None = Field(..., description="Items the loop goes over; None before the loop starts.")
