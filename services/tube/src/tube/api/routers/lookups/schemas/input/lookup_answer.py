from pydantic import BaseModel, Field, JsonValue


class LookupAnswer(BaseModel):
    """A public service's answer, as the company check sends it to be kept."""

    answer: JsonValue = Field(..., description="What the service answered, as the asker reads it.")
