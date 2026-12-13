from datetime import date

from pydantic import BaseModel, Field


class VideoText(BaseModel):
    """What the LLM gets to read."""

    title: str = Field(..., description="Title of the video.")
    creator_name: str = Field(..., description="Name of the channel.")
    published_on: date = Field(..., description="Day it was published.")
    transcript: str = Field(..., description="Whole transcript, without timestamps.")

    def to_message(self) -> str:
        """Write it as the message every provider gets.

        :returns: what is known about the video, then the transcript.
        """
        return (
            f"Title: {self.title}\n"
            f"Channel: {self.creator_name}\n"
            f"Published: {self.published_on.isoformat()}\n\n"
            f"<transcript>\n{self.transcript}\n</transcript>"
        )
