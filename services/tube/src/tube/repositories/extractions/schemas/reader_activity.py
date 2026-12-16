import json
from datetime import datetime

from pydantic import BaseModel, Field


class ReaderActivity(BaseModel):
    """What one reader, a model at a provider, did lately."""

    provider: str = Field(..., description="Who runs the model: local, openai, ...")
    model: str = Field(..., description="The model the reader asked for.")
    processed: int = Field(..., description="Videos it processed since the moment asked about.")
    failed: int = Field(..., description="Answers it gave that were unusable since then.")
    last_processed_at: datetime | None = Field(..., description="When it last processed a video, ever.")
    last_failed_at: datetime | None = Field(..., description="When it last gave an unusable answer, ever.")
    last_error: str | None = Field(..., description="What went wrong that time. Null when it never failed.")

    @property
    def last_error_message(self) -> str | None:
        """The last error in a few words.

        :returns: its message when the runner stored it as JSON, as Windmill does; else the error as stored.
        """
        try:
            stored = json.loads(self.last_error or "")
        except json.JSONDecodeError:
            return self.last_error
        return stored.get("message", self.last_error) if isinstance(stored, dict) else self.last_error
