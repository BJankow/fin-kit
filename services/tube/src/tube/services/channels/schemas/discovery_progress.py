from datetime import date, datetime

from pydantic import BaseModel, Field

from tube.enums import DiscoveryStep


class DiscoveryProgress(BaseModel):
    """How far the discovery running now got. Kept in memory: a restart ends the discovery with it."""

    started_at: datetime = Field(..., description="When the discovery started.")
    published_from: date | None = Field(..., description="First day of the span; None for the hourly discovery.")
    published_to: date | None = Field(..., description="Last day of the span; None for the hourly discovery.")
    step: DiscoveryStep = Field(..., description="What it does now.")
    channel_name: str | None = Field(..., description="The channel it reads now; None outside the channel steps.")
    channel_number: int = Field(..., description="Which of the channels it reads now, from 1; 0 before the first.")
    channels: int = Field(..., description="Channels it reads.")
    done: int = Field(..., description="Items of the step done: feeds, pages or captions.")
    total: int | None = Field(..., description="Items of the step; None until known.")
