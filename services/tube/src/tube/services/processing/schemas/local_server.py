from pydantic import BaseModel, Field

from tube.clients.lm_studio import ServerModel


class LocalServer(BaseModel):
    """LM Studio's server on this machine, which local readers need running."""

    is_up: bool = Field(..., description="Whether it answers.")
    loaded_models: list[ServerModel] = Field(..., description="Models in memory now. Empty when it is down.")
