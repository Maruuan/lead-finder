from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Worker configuration from environment (.env). Secrets never logged."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str
    internal_api_token: str = Field(min_length=32)
    media_root: str = "/data/media"
    log_level: str = "INFO"
    # Apify (Phase 3). Empty is allowed so the stack boots before keys exist; jobs then fail clearly.
    apify_token: str = ""
    apify_actor_id: str = ""
    apify_api_base_url: str = "https://api.apify.com"
    apify_webhook_secret: str = ""
    public_base_url: str = ""  # e.g. https://leads.example.com; empty -> poll runs instead of webhooks

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        # Prisma uses postgresql://; SQLAlchemy needs the psycopg3 driver name.
        for prefix in ("postgresql://", "postgres://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
