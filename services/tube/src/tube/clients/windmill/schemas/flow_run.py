from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from tube.enums import JobState


class FlowRun(BaseModel):
    """A run of a flow or script: going, due now, or finished."""

    job_id: str = Field(..., description="Windmill's job ID of the run.")
    path: str = Field(..., description="The flow's or script's path, such as f/jobs/process_videos.")
    state: JobState = Field(..., description="Where it stands.")
    args: dict[str, Any] = Field(
        ..., description="Its inputs by name; empty for a finished run, whose list leaves them out."
    )
    started_at: datetime | None = Field(..., description="When a worker took it; None while it waits for one.")
    duration_ms: int | None = Field(..., description="How long it took; None until it finished.")
    loop_done: int = Field(..., description="Items its loop finished; 0 when it has none.")
    loop_total: int | None = Field(
        ..., description="Items its loop goes over; None before the loop starts or without one."
    )
