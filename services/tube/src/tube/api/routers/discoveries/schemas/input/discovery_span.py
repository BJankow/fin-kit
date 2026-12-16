from datetime import date

from pydantic import BaseModel, Field, model_validator


class DiscoverySpan(BaseModel):
    """A channel, or every followed one, and the days whose videos to discover."""

    channel_id: str | None = Field(
        default=None, description="YouTube channel ID of a followed channel; left out for every followed channel."
    )
    published_from: date = Field(..., description="First day of the span.")
    published_to: date = Field(..., description="Last day of the span, included.")

    @model_validator(mode="after")
    def _from_before_to(self) -> "DiscoverySpan":
        if self.published_from > self.published_to:
            raise ValueError("published_from is after published_to")
        return self
