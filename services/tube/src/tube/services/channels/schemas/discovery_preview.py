from pydantic import BaseModel, Field


class DiscoveryPreview(BaseModel):
    """What discovering a channel's videos of a date span would bring, before anything is saved."""

    listed: int = Field(
        ..., description="Videos that seem to be from the span, by YouTube's approximate dates; about, not exact."
    )
    stored: int = Field(..., description="Of those, how many Tube already has.")
