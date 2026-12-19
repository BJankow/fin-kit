from datetime import datetime

from pydantic import BaseModel, Field

from tube.enums import JobState

from .job_video import JobVideo


class Job(BaseModel):
    """One job, run by Windmill or, for a discovery of older videos, inside Tube."""

    name: str = Field(..., description="What kind of job: Process, Discover, Check companies, ...")
    job_id: str | None = Field(..., description="Windmill's job ID; None for a discovery run inside Tube.")
    state: JobState = Field(..., description="Where it stands.")
    started_at: datetime | None = Field(..., description="When it started; None while it waits for a worker.")
    duration_ms: int | None = Field(..., description="How long it took; None until it finished.")
    detail: str = Field(..., description="What it was asked to do, such as the scope and limit; empty when unknown.")
    step: str = Field(..., description="The step it is on of how many, such as 1 / 2; empty for a single step.")
    step_name: str = Field(..., description="What that step does, as the flow names it; empty when unknown.")
    progress: str = Field(..., description="How far that step got, such as 15 / 61; empty when it does not say.")
    videos: list[JobVideo] = Field(
        ..., description="A processing run's videos: read, then held now, in order; empty for other jobs."
    )
    videos_left: int = Field(..., description="Videos a running processing run has yet to claim; 0 otherwise.")
