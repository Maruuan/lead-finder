"""Runtime configuration, read from environment variables (see .env.example)."""

from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str = Field(description="postgresql://user:pass@host:5432/db")
    redis_url: str = "redis://redis:6379/0"
    admin_username: str = "admin"
    internal_api_token: SecretStr = SecretStr("")
    media_root: str = "/data/media"
    log_level: str = "INFO"

    # Third-party keys: used from Phase 2 on. Listed here so secrets are redacted
    # from logs from day one.
    apify_token: SecretStr = SecretStr("")
    apify_webhook_secret: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")
    serper_api_key: SecretStr = SecretStr("")
    serpapi_api_key: SecretStr = SecretStr("")
    decodo_serp_username: SecretStr = SecretStr("")
    decodo_serp_password: SecretStr = SecretStr("")

    @field_validator("admin_username")
    @classmethod
    def _normalize_username(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("ADMIN_USERNAME must not be empty")
        return value

    @property
    def sqlalchemy_url(self) -> str:
        """DATABASE_URL is shared with Prisma (postgresql://); SQLAlchemy needs the driver."""
        url = self.database_url
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    def secret_values(self) -> list[str]:
        values = [
            getattr(self, name).get_secret_value()
            for name, field in type(self).model_fields.items()
            if field.annotation is SecretStr
        ]
        return [v for v in values if len(v) >= 6]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # values come from the environment
