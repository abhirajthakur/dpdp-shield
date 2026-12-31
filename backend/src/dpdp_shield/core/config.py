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


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


settings = get_settings()
