from pydantic import BaseModel, Field

from .company import Company
from .other_topic import OtherTopic


class Insight(BaseModel):
    """What was read from one video, with every quote checked."""

    companies: list[Company] = Field(..., description="Companies the video talks about.")
    other_topics: list[OtherTopic] = Field(..., description="Other topics, in short.")
    summary: str = Field(..., description="Summary of the whole video.")
    watch_score_reason: str = Field(..., description="Why the video is worth watching, or not.")
    watch_score: int = Field(..., ge=1, le=10, description="How much it is worth watching.")
