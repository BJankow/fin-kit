from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings that do not change what the LLM returns; those are in clients/llm/extraction_config."""

    # /run/build-info: not secrets, but the two files about the commit that the image build writes
    model_config = SettingsConfigDict(extra="ignore", env_prefix="TUBE_", secrets_dir="/run/build-info")

    poll_minutes: int = Field(..., ge=5, description="Minutes between two checks for new videos.")
    git_commit: str = Field(..., min_length=7, description="Commit the service was built from.")
    has_uncommitted_changes: bool = Field(..., description="Whether the build had changes outside that commit.")
