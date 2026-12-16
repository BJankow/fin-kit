from datetime import datetime

from pydantic import BaseModel, Field

from tube.repositories.company_profiles import CompanyProfileRecord
from tube.repositories.extractions import ExtractionRecord


class VideoInsight(BaseModel):
    """A video and what was read from it."""

    id: str = Field(..., description="YouTube video ID.")
    title: str = Field(..., description="Title of the video.")
    creator_id: str = Field(..., description="YouTube channel ID.")
    creator_name: str = Field(..., description="Name of the channel.")
    published_at: datetime = Field(..., description="When it was published.")
    has_transcript: bool = Field(..., description="Whether its captions were downloaded.")
    extraction: ExtractionRecord | None = Field(
        ..., description="Current result, or else the last failure. Null when never read."
    )
    listings: dict[str, CompanyProfileRecord] = Field(
        ...,
        description="The stock listing that confirmed each company its result mentions, by company key; companies "
        "with none are left out, and are not shown.",
    )
    spellings: dict[str, str] = Field(
        ...,
        description="Misspellings of its confirmed companies in its text, each with the listing's name to show "
        "instead; the text itself stays as the reader wrote it.",
    )
    is_outdated: bool = Field(
        ..., description="Whether a newer model, instructions or JSON fields exist, so a rerun may be worth it."
    )
