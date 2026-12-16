from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from tube.constants import DATA_DIR


class Settings(BaseSettings):
    """Where Windmill is and the token that lets Tube start its processing flow."""

    model_config = SettingsConfigDict(
        extra="ignore",
        env_prefix="WINDMILL_",
        # /run/secrets: data/secrets mounted read-only in Docker; DATA_DIR / "secrets": without Docker
        secrets_dir=["/run/secrets", DATA_DIR / "secrets"],
    )

    url: str = Field(..., description="Address of Windmill's server as Tube's container reaches it.")
    workspace: str = Field(..., description="Windmill workspace that holds the processing flow.")
    token: SecretStr = Field(
        ..., description="Windmill token that may only start the processing flow and read its runs and schedule."
    )
