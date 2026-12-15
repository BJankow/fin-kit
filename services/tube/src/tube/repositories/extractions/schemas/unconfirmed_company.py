from datetime import datetime

from pydantic import BaseModel, Field

from tube.enums import ProfileStatus


class UnconfirmedCompany(BaseModel):
    """A company current results mention that no stock listing confirmed, so it is not counted."""

    key: str = Field(..., description="Key of the company in mentions.")
    name: str = Field(..., description="Its name in the newest video, as the reader wrote it.")
    ticker: str | None = Field(..., description="The reader's ticker guess in the newest video. Null when none.")
    videos: int = Field(..., description="Videos that mention it.")
    status: ProfileStatus | None = Field(
        ..., description="not_found when checked with no listing; null when not checked yet."
    )
    checked_at: datetime | None = Field(..., description="When it was checked. Null when not checked yet.")
