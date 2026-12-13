from pydantic import BaseModel, Field

from tube.enums import Provider


class Producer(BaseModel):
    """The version of the repo that produces extractions."""

    provider: Provider = Field(..., description="Who ran the model.")
    model_requested: str = Field(..., description="Model name from the tracked configuration.")
    git_commit: str = Field(..., description="Commit the service was built from.")
    has_uncommitted_changes: bool = Field(..., description="Whether the build had changes outside that commit.")
    fingerprint: str = Field(
        ..., description="Hash of the instructions, JSON fields, provider, model and its settings."
    )
