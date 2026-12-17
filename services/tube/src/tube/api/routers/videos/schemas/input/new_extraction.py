from pydantic import BaseModel, Field

from tube.schemas import InsightDraft
from tube.services.extractions import Reader


class NewExtraction(BaseModel):
    """What a reader found in a video, before Tube checks its quotes."""

    reader: Reader = Field(..., description="Who read the video.")
    model_returned: str = Field(..., description="Model name the provider's answer gave.")
    insight_draft: InsightDraft = Field(..., description="The reader's answer.")
    duration_ms: int | None = Field(
        default=None, description="How long the model took to read the video; null when the reader cannot tell."
    )
    job_id: str | None = Field(default=None, description="The Windmill run that read it; null when unknown.")
