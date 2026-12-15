from pydantic import BaseModel, Field


class OtherTopicDraft(BaseModel):
    """A topic that is not one company, as the LLM returns it."""

    quote: str = Field(
        ..., description="The creator's words that show it best, copied exactly, 4 to 30 words in one piece."
    )
    topic: str = Field(..., description="Name of the topic in a few words, such as: US interest rates.")
    summary: str = Field(..., description="What was said about it, in one or two sentences.")
