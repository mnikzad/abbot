from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the Abbot toolkit service."""

    model_config = SettingsConfigDict(
        env_prefix="TOOLKIT_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "abbot-toolkit"
    host: str = "0.0.0.0"
    port: int = 8787
    log_level: str = "INFO"
    request_id_header: str = "X-Request-ID"

    profile_dir: Path = Field(
        default_factory=lambda: Path.home() / ".abbot" / "profiles" / "default"
    )
    cdp_url: str | None = None
    agent_browser_bin: str = "agent-browser"
    browser_idle_timeout_ms: int = 60_000
    default_browser_backend: str = "playwright"
    playwright_max_concurrency: int = 1

    http_timeout_seconds: float = 20.0
    http_user_agent: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )

    render_enabled: bool = True
    render_timeout_seconds: int = 30
    render_settle_seconds: int = 8
    render_wait_ms: int = 500
    min_chars: int = 250


settings = Settings()


def get_settings() -> Settings:
    """Return a fresh Settings instance from the current environment."""
    return Settings()
