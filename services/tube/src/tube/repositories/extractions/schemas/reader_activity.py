from datetime import datetime

from pydantic import BaseModel, Field

from .error_message import error_message
from .reading import Reading


class ReaderActivity(BaseModel):
    """What one reader, a model at a provider, did lately."""

    provider: str = Field(..., description="Who runs the model: local, openai, ...")
    model: str = Field(..., description="The model the reader asked for.")
    processed: int = Field(..., description="Videos it processed since the moment asked about.")
    failed: int = Field(..., description="Answers it gave that were unusable since then.")
    last_processed_at: datetime | None = Field(..., description="When it last processed a video, ever.")
    last_failed_at: datetime | None = Field(..., description="When it last gave an unusable answer, ever.")
    last_error: str | None = Field(..., description="What went wrong that time. Null when it never failed.")
    readings: list[Reading] = Field(..., description="What it read or failed to since that moment, the newest first.")

    @property
    def last_error_message(self) -> str | None:
        """The last error in a few words.

        :returns: its message when the runner stored it as JSON, as Windmill does; else the error as stored.
        """
        return error_message(self.last_error)
