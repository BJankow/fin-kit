from pydantic import BaseModel, Field


class RiskDraft(BaseModel):
    """A risk as the LLM returns it, with the quote not checked yet."""

    quote: str = Field(
        ..., description="The creator's words naming this risk, copied exactly, 4 to 30 words in one piece."
    )
    text: str = Field(..., description="The risk in one sentence, based only on the quote and what surrounds it.")
