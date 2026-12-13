from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

from tube.constants import DATA_DIR


class Settings(BaseSettings):
    """Connection to Postgres."""

    model_config = SettingsConfigDict(
        extra="ignore",
        env_prefix="DB_",
        # /run/database-secrets: the database module's secrets in Docker; DATA_DIR / "secrets": without Docker
        secrets_dir=["/run/database-secrets", DATA_DIR / "secrets"],
    )

    host: str = Field(..., description="Host name of Postgres.")
    port: int = Field(..., description="Port of Postgres.")
    name: str = Field(..., description="Name of the database.")
    user: str = Field(..., description="Database user.")
    password: SecretStr = Field(..., description="Password of the database user.")

    @property
    def url(self) -> URL:
        """Build the connection URL.

        :returns: URL for the async driver.
        """
        return URL.create(
            "postgresql+asyncpg",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.name,
        )
