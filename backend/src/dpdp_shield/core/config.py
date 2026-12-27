"""Typed application settings loaded from .env via pydantic-settings.

All configuration comes from here. No os.getenv elsewhere in the project.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "dpdp-shield"
    environment: str = "development"
    vault_encryption_key: str = ""
    vault_db_path: str = "data/vault.sqlite"

    # LLM configuration
    llm_provider: str = "fake"  # "fake" or "groq"
    groq_model: str = "openai/gpt-oss-20b"
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"

    # Audit configuration
    audit_db_path: str = "data/audit.sqlite"

    # Chroma configuration
    chroma_db_path: str = "data/chroma.sqlite"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


settings = get_settings()
