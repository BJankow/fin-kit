from pydantic import BaseModel, Field


class CompanyToProfile(BaseModel):
    """A company the videos mention whose profile is missing or old."""

    key: str = Field(..., description="Key of the company in mentions.")
    name: str = Field(..., description="Its name in the newest video, as the creator said it.")
    ticker: str | None = Field(..., description="Its ticker in the newest video, a reader's guess. Null when none.")
    summary: str = Field(..., description="What the newest video says about it, for telling similar names apart.")
    symbol: str | None = Field(
        ...,
        description="The listing confirmed before, when the profile is only old: a checker refreshes it without "
        "searching again. Null when none was confirmed.",
    )
