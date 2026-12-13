from pydantic import BaseModel, Field

from tube.schemas import Insight


class CheckedInsight(BaseModel):
    """A result after its quotes were looked up in the transcript."""

    insight: Insight = Field(..., description="The result, holding only what has a found quote.")
    quotes_total: int = Field(..., description="Quotes the LLM gave.")
    rejected_quotes: list[str] = Field(..., description="Those of them not found.")
