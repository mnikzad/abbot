from __future__ import annotations

from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the Abbot store service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    app_name: str = Field(default="abbot-store", validation_alias="STORE_APP_NAME")
    host: str = Field(default="0.0.0.0", validation_alias="STORE_HOST")
    port: int = Field(default=8788, validation_alias="STORE_PORT")
    log_level: str = Field(default="INFO", validation_alias="STORE_LOG_LEVEL")
    request_id_header: str = Field(
        default="X-Request-ID", validation_alias="STORE_REQUEST_ID_HEADER"
    )

    database_url: str | None = Field(default=None, validation_alias="STORE_DATABASE_URL")
    pg_host: str = Field(default="localhost", validation_alias="STORE_PGHOST")
    pg_port: int = Field(default=5432, validation_alias="STORE_PGPORT")
    pg_user: str = Field(default="n8n", validation_alias="POSTGRES_NON_ROOT_USER")
    pg_password: str = Field(default="", validation_alias="POSTGRES_NON_ROOT_PASSWORD")
    pg_database: str = Field(default="jobs", validation_alias="POSTGRES_JOB_DB")
    db_pool_min_size: int = Field(default=1, validation_alias="STORE_DB_POOL_MIN_SIZE")
    db_pool_max_size: int = Field(default=10, validation_alias="STORE_DB_POOL_MAX_SIZE")

    def resolved_database_url(self) -> str:
        """Return explicit STORE_DATABASE_URL or assemble a libpq URI from Postgres fields."""
        if self.database_url:
            return self.database_url
        user = quote_plus(self.pg_user)
        password = quote_plus(self.pg_password)
        auth = f"{user}:{password}@" if self.pg_password else f"{user}@"
        return f"postgresql://{auth}{self.pg_host}:{self.pg_port}/{self.pg_database}"


settings = Settings()
