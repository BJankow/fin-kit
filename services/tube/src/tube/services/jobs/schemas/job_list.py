from pydantic import BaseModel, Field

from .job import Job


class JobList(BaseModel):
    """The jobs going now and those that finished lately."""

    active: list[Job] = Field(..., description="Jobs going or due now, newest first.")
    finished: list[Job] = Field(
        ..., description="Jobs that finished lately, newest first; runs that found nothing to do are left out."
    )
    windmill_answers: bool = Field(..., description="False when Windmill did not answer, so its jobs are missing.")
