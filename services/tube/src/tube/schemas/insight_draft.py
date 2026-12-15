from typing import Literal

from pydantic import BaseModel, Field

from .company_draft import CompanyDraft
from .other_topic_draft import OtherTopicDraft


class InsightDraft(BaseModel):
    """The whole JSON the LLM returns for one video."""

    companies: list[CompanyDraft] = Field(
        ..., description="Every company, fund or cryptocurrency the creator says something about. May be empty."
    )
    other_topics: list[OtherTopicDraft] = Field(
        ..., description="Other topics about markets, the economy or investing, at most 6. May be empty."
    )
    summary: str = Field(..., description="What the video is about, in two or three sentences.")
    watch_score_reason: str = Field(
        ..., description="In one sentence, what an investor gains by watching it instead of reading this result."
    )
    watch_score: Literal[1, 2, 3, 4, 5, 6, 7, 8, 9, 10] = Field(
        ...,
        description="Follows from watch_score_reason. 1: nothing beyond this result. 10: must be watched in full.",
    )
