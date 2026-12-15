from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings of the service. Tube calls no model: readers outside it, such as Windmill's, do."""

    # /run/build-info: not secrets, but the two files about the commit that the image build writes
    model_config = SettingsConfigDict(extra="ignore", env_prefix="TUBE_", secrets_dir="/run/build-info")

    git_commit: str = Field(..., min_length=7, description="Commit the service was built from.")
    has_uncommitted_changes: bool = Field(..., description="Whether the build had changes outside that commit.")
