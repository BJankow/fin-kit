from pydantic import BaseModel, Field

from .quote import Quote


class Risk(BaseModel):
    """A risk the creator names."""

    quote: Quote = Field(..., description="Where the creator names it.")
    text: str = Field(..., description="The risk in one sentence.")
