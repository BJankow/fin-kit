from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from tube.constants import DATA_DIR


class Settings(BaseSettings):
    """Access to the providers. Which one is used, and its model, is tracked in extraction_config."""

    model_config = SettingsConfigDict(
        extra="ignore",
        # no prefix: each key has the name its provider gives it
        # /run/secrets: data/secrets mounted read-only in Docker; DATA_DIR / "secrets": without Docker
        secrets_dir=["/run/secrets", DATA_DIR / "secrets"],
    )

    # optional here: only the chosen provider's key is needed, and build_llm_client stops the start without it
    anthropic_api_key: SecretStr | None = Field(default=None, description="Key for Claude.")
    openai_api_key: SecretStr | None = Field(default=None, description="Key for OpenAI.")
    openrouter_api_key: SecretStr | None = Field(default=None, description="Key for OpenRouter.")
    gemini_api_key: SecretStr | None = Field(default=None, description="Key for Gemini.")
    local_llm_url: str = Field(..., description="Address of a local server that speaks OpenAI's format, with /v1.")
