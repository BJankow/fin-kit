from pydantic import BaseModel, Field

from .insight_draft import InsightDraft


class LlmReply(BaseModel):
    """The LLM's answer and the model that gave it."""

    insight_draft: InsightDraft = Field(..., description="The answer, with quotes not checked yet.")
    model_returned: str = Field(..., description="Model name the provider reports.")
