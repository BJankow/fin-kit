from pydantic import BaseModel, Field


class CheckReport(BaseModel):
    """What one check of the followed channels did."""

    channels: int = Field(..., description="Followed channels whose feed was read.")
    new_videos: int = Field(..., description="Videos found that were not known before.")
    transcripts: int = Field(..., description="Transcripts downloaded.")
    icons: int = Field(..., description="Channel pictures looked up, once a day each.")
