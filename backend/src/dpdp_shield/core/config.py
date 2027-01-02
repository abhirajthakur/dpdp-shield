"""Typed application settings loaded from .env via pydantic-settings.

All configuration comes from here. No os.getenv elsewhere in the project.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "dpdp-shield"
    environment: str = "development"
    log_level: str = "INFO"
    vault_encryption_key: str = ""

    # Postgres configuration
    database_url: str = "postgresql+psycopg://dpdp:dpdp@localhost:5432/dpdp_shield"
    test_database_url: str = "postgresql+psycopg://dpdp:dpdp@localhost:5432/dpdp_shield_test"

    # LLM configuration
    llm_provider: str = "fake"  # "fake" or "groq"
    groq_model: str = "openai/gpt-oss-20b"
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"

    # Purposes accepted on chat calls.
    allowed_purposes: list[str] = [
        "chat",
        "support",
        "kyc",
        "kyc_update",
        "account_update",
        "upi_issue",
        "account_complaint",
    ]

    # Browser session authentication
    session_cookie_name: str = "dpdp_session"
    session_idle_timeout_minutes: int = 60
    session_max_lifetime_hours: int = 168
    allowed_origins: list[str] = ["http://localhost:5173"]

    # In-memory auth rate limits (per client IP and endpoint)
    auth_login_rate_limit: int = 10
    auth_signup_rate_limit: int = 5
    auth_rate_limit_window_seconds: int = 60

    def is_local_development(self) -> bool:
        """Return whether cookies may omit ``Secure`` for local development."""
        return self.environment.strip().lower() in {"development", "local"}


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


settings = get_settings()
