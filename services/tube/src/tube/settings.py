from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings that do not change what the LLM returns; those are in clients/llm/extraction_config."""

    model_config = SettingsConfigDict(extra="ignore", env_prefix="TUBE_")

    channel_ids: list[str] = Field(..., min_length=1, description="IDs of the YouTube channels to follow.")
    poll_minutes: int = Field(..., ge=5, description="Minutes between two checks for new videos.")
    git_commit: str = Field(..., min_length=7, description="Commit the service was built from.")
    has_uncommitted_changes: bool = Field(..., description="Whether the build had changes outside that commit.")
