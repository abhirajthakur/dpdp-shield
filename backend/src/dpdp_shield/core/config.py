"""Typed application settings loaded from .env via pydantic-settings.

All configuration comes from here. No os.getenv elsewhere in the project.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "dpdp-shield"
    environment: str = "development"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }


settings = Settings()
