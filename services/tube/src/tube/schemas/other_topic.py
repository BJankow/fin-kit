from pydantic import BaseModel, Field

from .quote import Quote


class OtherTopic(BaseModel):
    """A topic that is not one company, such as interest rates."""

    quote: Quote = Field(..., description="Where it is discussed.")
    topic: str = Field(..., description="Name of the topic.")
    summary: str = Field(..., description="What was said, in one or two sentences.")
