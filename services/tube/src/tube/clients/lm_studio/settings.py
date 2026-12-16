from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Where LM Studio's server is. Tube only asks which models it holds; it never runs one."""

    model_config = SettingsConfigDict(extra="ignore", env_prefix="LM_STUDIO_")

    url: str = Field(..., description="Address of LM Studio's server as Tube's container reaches it.")
