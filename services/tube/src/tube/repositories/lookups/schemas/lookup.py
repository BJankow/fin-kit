from datetime import datetime

from pydantic import BaseModel, Field, JsonValue


class Lookup(BaseModel):
    """A public service's answer to one question, as kept."""

    answer: JsonValue = Field(..., description="What the service answered, as the asker reads it.")
    fetched_at: datetime = Field(..., description="When it answered.")
