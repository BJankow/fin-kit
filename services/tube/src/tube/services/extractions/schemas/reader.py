from pydantic import BaseModel, Field

from tube.enums import Provider


class Reader(BaseModel):
    """Who read a video outside Tube, such as a Windmill agent."""

    provider: Provider = Field(..., description="Who ran the model.")
    model_requested: str = Field(..., description="Model the reader asked for.")
    fingerprint: str = Field(
        ...,
        description="Version of the reader, such as the agent's hash in Windmill. A new version gets new attempts.",
    )
