import os
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Faam Organic Harvest"
    environment: str = "development"
    secret_key: str = "development-only-change-me"
    access_token_expire_minutes: int = Field(default=60, ge=1, le=1440)
    database_url: str = "sqlite:////tmp/ghizer_dev.db" if os.getenv("VERCEL") else "sqlite:///./ghizer_dev.db"
    cors_origins: str = "http://localhost:8000"
    admin_email: str = "admin@faamorganicharvest.pk"
    admin_password: str = ""
    shipping_fee_pkr: int = Field(default=250, ge=0)
    free_shipping_threshold_pkr: int = Field(default=5000, ge=0)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Ensure managed Postgres URLs use the psycopg v3 SQLAlchemy driver."""
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg://" + value[len("postgres://") :]
            if value.startswith("postgresql://"):
                return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @model_validator(mode="after")
    def production_secrets_are_configured(self) -> "Settings":
        if self.environment.lower() == "production":
            if len(self.secret_key) < 32 or self.secret_key == "development-only-change-me":
                raise ValueError("Set a unique SECRET_KEY of at least 32 characters in production.")
            if not self.admin_password or len(self.admin_password) < 12:
                raise ValueError("Set an ADMIN_PASSWORD of at least 12 characters in production.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
