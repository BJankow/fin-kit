from pydantic import BaseModel, Field


class ServerModel(BaseModel):
    """A model LM Studio holds."""

    id: str = Field(..., description="The model's name, as a request names it.")
    is_loaded: bool = Field(..., description="Whether it is in memory now, ready to answer at once.")
    context_length: int | None = Field(..., description="Context it was loaded with. Null when not loaded.")
