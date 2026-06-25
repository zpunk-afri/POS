"""Application settings loaded from environment variables.

Only bootstrap-level settings (DB URL, KMS master key, env name) live here.
All runtime/business config (JWT TTLs, integration endpoints, etc.) is loaded
from PostgreSQL via core.config_service.
"""
import os
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")


class Settings:
    """Bootstrap settings — required for the app to even boot."""

    DATABASE_URL: str = os.environ["DATABASE_URL"]
    MASTER_KMS_KEY: str = os.environ["MASTER_KMS_KEY"]
    JWT_ISSUER: str = os.environ.get("JWT_ISSUER", "smartpos")
    JWT_AUDIENCE: str = os.environ.get("JWT_AUDIENCE", "smartpos-mobile")
    APP_ENV: str = os.environ.get("APP_ENV", "development")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
