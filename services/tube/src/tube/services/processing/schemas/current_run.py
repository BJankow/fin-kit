from datetime import datetime

from pydantic import BaseModel, Field

from tube.enums import WaitingScope


class CurrentRun(BaseModel):
    """The processing run going or due now, as Windmill reports it."""

    job_id: str = Field(..., description="Windmill's ID of the run.")
    started_at: datetime | None = Field(..., description="When it started; None while it waits for a worker.")
    video_id: str | None = Field(..., description="The one video it processes again; None for videos that wait.")
    scope: WaitingScope | None = Field(..., description="Which waiting videos it takes; None for one video.")
    done: int = Field(..., description="Videos processed so far.")
    total: int | None = Field(..., description="Videos it processes; None until it has listed them.")
