from functools import lru_cache
from typing import Literal, Self

from email_validator import EmailNotValidError, validate_email
from pydantic import Field, SecretStr, field_validator, model_validator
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

    crossref_contact_email: str | None = None
    crossref_base_url: str = "https://api.crossref.org"
    crossref_rows: int = Field(default=100, ge=1, le=1000)
    crossref_connect_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    crossref_read_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    crossref_initial_lookback_days: int = Field(default=7, ge=1, le=90)

    openalex_api_key: str | None = Field(default=None, repr=False)
    openalex_base_url: str = "https://api.openalex.org"
    openalex_rows: int = Field(default=100, ge=1, le=100)
    openalex_connect_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    openalex_read_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    openalex_publication_overlap_days: int = Field(default=7, ge=1, le=30)
    openalex_bootstrap_max_pages: int = Field(default=5, ge=1, le=5)
    openalex_incremental_max_pages: int = Field(default=100, ge=1, le=100)
    openalex_rescan_interval_days: int = Field(default=7, ge=1, le=30)
    openalex_poll_interval_seconds: int = Field(default=10800, ge=3600, le=86400)

    arxiv_live_enabled: bool = False
    arxiv_oai_base_url: str = "https://oaipmh.arxiv.org/oai"
    arxiv_abs_base_url: str = "https://arxiv.org/abs"
    arxiv_connect_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    arxiv_read_timeout_seconds: float = Field(default=60.0, gt=0, le=120)
    arxiv_request_interval_seconds: float = Field(default=3.0, ge=3, le=60)
    arxiv_response_max_bytes: int = Field(default=33_554_432, ge=1_048_576, le=67_108_864)
    arxiv_initial_lookback_days: int = Field(default=14, ge=1, le=30)
    arxiv_window_days: int = Field(default=1, ge=1, le=7)
    arxiv_max_windows_per_task: int = Field(default=3, ge=1, le=10)
    arxiv_max_pages_per_task: int = Field(default=20, ge=1, le=100)
    arxiv_poll_interval_seconds: int = Field(default=86400, ge=3600, le=86400)

    source_circuit_error_threshold: int = Field(default=5, ge=2, le=20)
    source_circuit_cooldown_seconds: int = Field(default=900, ge=60, le=86400)
    source_global_failure_window_seconds: int = Field(default=60, ge=10, le=3600)
    source_global_failure_threshold: int = Field(default=10, ge=2, le=100)
    source_stale_recovery_seconds: int = Field(default=600, ge=360, le=86400)
    metrics_enabled: bool = True

    audit_ip_hash_key: SecretStr = Field(repr=False)

    session_cookie_secure: bool = False
    session_idle_seconds: int = Field(default=1800, ge=300, le=86400)
    session_absolute_seconds: int = Field(default=28800, ge=1800, le=604800)
    pre_session_seconds: int = Field(default=600, ge=60, le=3600)

    @field_validator("audit_ip_hash_key")
    @classmethod
    def validate_audit_ip_hash_key(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("AUDIT_IP_HASH_KEY must contain at least 32 bytes")
        return value

    @field_validator("crossref_contact_email", "openalex_api_key", mode="before")
    @classmethod
    def empty_secret_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("crossref_contact_email")
    @classmethod
    def normalize_crossref_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return validate_email(value.strip(), check_deliverability=False).normalized
        except EmailNotValidError as exc:
            raise ValueError("CROSSREF_CONTACT_EMAIL must be a valid email address") from exc

    @field_validator(
        "crossref_base_url", "openalex_base_url", "arxiv_oai_base_url", "arxiv_abs_base_url"
    )
    @classmethod
    def normalize_source_url(cls, value: str) -> str:
        return value.rstrip("/")

    @model_validator(mode="after")
    def validate_environment_security(self) -> Self:
        if self.environment == "production" and not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SECURE must be true in production")
        if self.environment == "production" and not self.crossref_base_url.startswith("https://"):
            raise ValueError("CROSSREF_BASE_URL must use HTTPS in production")
        if (
            self.environment == "production"
            and self.openalex_base_url != "https://api.openalex.org"
        ):
            raise ValueError("OPENALEX_BASE_URL must use the approved HTTPS host in production")
        if (
            self.environment == "production"
            and self.arxiv_oai_base_url != "https://oaipmh.arxiv.org/oai"
        ):
            raise ValueError("ARXIV_OAI_BASE_URL must use the approved HTTPS host in production")
        if self.environment == "production" and self.arxiv_abs_base_url != "https://arxiv.org/abs":
            raise ValueError("ARXIV_ABS_BASE_URL must use the approved HTTPS host in production")
        return self

    @property
    def session_cookie_name(self) -> str:
        return "__Host-paper_daily_session" if self.session_cookie_secure else "paper_daily_session"

    @property
    def pre_session_cookie_name(self) -> str:
        return (
            "__Host-paper_daily_pre_session"
            if self.session_cookie_secure
            else "paper_daily_pre_session"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
