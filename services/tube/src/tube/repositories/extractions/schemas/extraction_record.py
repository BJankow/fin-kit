from datetime import datetime

from pydantic import BaseModel, Field

from tube.enums import ExtractionStatus
from tube.schemas import Insight

from .producer import Producer


class ExtractionRecord(BaseModel):
    """A stored reading of a video."""

    id: int = Field(..., description="ID of the extraction.")
    video_id: str = Field(..., description="YouTube video ID.")
    created_at: datetime = Field(..., description="When it was made.")
    status: ExtractionStatus = Field(..., description="How it ended.")
    producer: Producer = Field(..., description="Version that made it.")
    model_returned: str | None = Field(..., description="Model name the provider reported. Null when it failed.")
    insight: Insight | None = Field(..., description="The result. Null when it failed.")
    error: str | None = Field(..., description="Why it failed. Null when it did not.")
    quotes_total: int = Field(..., description="Quotes the LLM gave.")
    rejected_quotes: list[str] = Field(..., description="Those of them not found in the transcript.")
