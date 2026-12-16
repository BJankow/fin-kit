from datetime import datetime

from pydantic import BaseModel, Field


class ListedVideo(BaseModel):
    """A video on a channel's Videos tab, before its own page is read."""

    id: str = Field(..., description="YouTube video ID.")
    approximate_published_at: datetime = Field(
        ...,
        description='When it was published, from YouTube\'s "3 weeks ago": the further back, the rougher, '
        'about half a month off at "2 months ago".',
    )
