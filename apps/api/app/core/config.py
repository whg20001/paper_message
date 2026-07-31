from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Paper Daily API"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    database_url: str = Field(repr=False)
    redis_url: str = Field(repr=False)
    celery_broker_url: str = Field(repr=False)
    celery_result_backend: str = Field(repr=False)

    allowed_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:8080"]
    trusted_hosts: list[str] = ["localhost", "127.0.0.1", "api", "testserver"]
    dependency_timeout_seconds: float = Field(default=2.0, gt=0, le=10)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
