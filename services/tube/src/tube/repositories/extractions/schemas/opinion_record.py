from datetime import datetime

from pydantic import BaseModel, Field

from tube.enums import Answer, Conviction, HoldingPeriod, Stance
from tube.schemas import Risk


class OpinionRecord(BaseModel):
    """One video's view of a company, and where in the video it is said."""

    stance: Stance = Field(..., description="The view the video takes.")
    conviction: Conviction = Field(..., description="How strongly the creator speaks.")
    holding_period: HoldingPeriod = Field(..., description="How long the creator means to hold it.")
    paid_by_company: Answer = Field(..., description="Whether the company pays the creator.")
    risks: list[Risk] = Field(..., description="Risks the creator names for it.")
    video_id: str = Field(..., description="YouTube video ID.")
    video_title: str = Field(..., description="The video's title.")
    creator_name: str = Field(..., description="The channel's name.")
    published_at: datetime = Field(..., description="When the video was published.")
    timestamp_s: int = Field(..., description="Second of the video its earliest quote about the company starts at.")
