from pydantic import BaseModel, Field


class ProcessingRun(BaseModel):
    """A processing run Tube asked Windmill for."""

    job_id: str = Field(..., description="Windmill's ID of the run.")
    limit: int = Field(..., description="At most this many videos it processes, newest first.")
    model: str = Field(..., description="Model the reader uses, the same as on schedule.")
