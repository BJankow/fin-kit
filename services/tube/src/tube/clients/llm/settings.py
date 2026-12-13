from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from tube.constants import DATA_DIR


class Settings(BaseSettings):
    """Access to the Claude API. The model is not here: it is tracked in extraction_config."""

    model_config = SettingsConfigDict(
        extra="ignore",
        env_prefix="ANTHROPIC_",
        # /run/secrets: data/secrets mounted read-only in Docker; DATA_DIR / "secrets": without Docker
        secrets_dir=["/run/secrets", DATA_DIR / "secrets"],
    )

    api_key: SecretStr = Field(..., min_length=1, description="Anthropic API key.")
