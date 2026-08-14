import os
from functools import lru_cache
from typing import Literal, Self

from email_validator import EmailNotValidError, validate_email
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.secret_files import (
    SecretFileError,
    build_postgres_url,
    read_secret_file,
    require_production_secret_path,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Paper Daily API"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    deployment_mode: Literal["development", "staging", "server"] = "development"
    app_domain: str | None = None
    log_level: str = "INFO"

    database_url: str = Field(default="", repr=False)
    postgres_host: str = "postgres"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = "paper_daily"
    postgres_user: str = "paper_daily"
    postgres_password: SecretStr | None = Field(default=None, repr=False)
    postgres_password_file: str | None = None

    redis_url: str = Field(repr=False)
    celery_broker_url: str = Field(repr=False)
    celery_result_backend: str = Field(repr=False)
    celery_visibility_timeout_seconds: int = Field(default=3600, ge=5, le=86400)

    allowed_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:8080"]
    trusted_hosts: list[str] = ["localhost", "127.0.0.1", "api", "testserver"]
    dependency_timeout_seconds: float = Field(default=2.0, gt=0, le=10)
    https_port: int = Field(default=18443, ge=1, le=65535)
    request_body_max_bytes: int = Field(default=65536, ge=1024, le=1_048_576)

    crossref_contact_email: str | None = None
    crossref_contact_email_file: str | None = None
    crossref_base_url: str = "https://api.crossref.org"
    crossref_rows: int = Field(default=100, ge=1, le=1000)
    crossref_connect_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    crossref_read_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    crossref_initial_lookback_days: int = Field(default=7, ge=1, le=90)

    openalex_api_key: str | None = Field(default=None, repr=False)
    openalex_api_key_file: str | None = None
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

    audit_ip_hash_key: SecretStr = Field(default=SecretStr(""), repr=False)
    audit_ip_hash_key_file: str | None = None

    session_cookie_secure: bool = False
    session_idle_seconds: int = Field(default=1800, ge=300, le=86400)
    session_absolute_seconds: int = Field(default=28800, ge=1800, le=604800)
    pre_session_seconds: int = Field(default=600, ge=60, le=3600)

    @field_validator("audit_ip_hash_key")
    @classmethod
    def validate_audit_ip_hash_key(cls, value: SecretStr) -> SecretStr:
        if value.get_secret_value() and len(value.get_secret_value().encode("utf-8")) < 32:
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
        return cls._validated_email(value)

    @field_validator(
        "crossref_base_url", "openalex_base_url", "arxiv_oai_base_url", "arxiv_abs_base_url"
    )
    @classmethod
    def normalize_source_url(cls, value: str) -> str:
        return value.rstrip("/")

    @model_validator(mode="after")
    def validate_and_load_configuration(self) -> Self:
        if self.environment == "production":
            self._validate_production_configuration()
            self._load_production_secrets()
        else:
            if not self.database_url:
                raise ValueError("DATABASE_URL is required")
            if not self.audit_ip_hash_key.get_secret_value():
                raise ValueError("AUDIT_IP_HASH_KEY is required")
        return self

    def _validate_production_configuration(self) -> None:
        if self.deployment_mode not in {"staging", "server"}:
            raise ValueError("DEPLOYMENT_MODE must be staging or server in production")
        if not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SECURE must be true in production")
        if self.request_body_max_bytes != 65536:
            raise ValueError("REQUEST_BODY_MAX_BYTES must be 65536 in production")
        if self.arxiv_live_enabled:
            raise ValueError("ARXIV_LIVE_ENABLED must be false in production")
        if self.deployment_mode == "server" and self.celery_visibility_timeout_seconds != 3600:
            raise ValueError("CELERY_VISIBILITY_TIMEOUT_SECONDS must be 3600 in server mode")
        if self.database_url or os.environ.get("DATABASE_URL"):
            raise ValueError("DATABASE_URL must not be set directly in production")
        for name, value in (
            ("POSTGRES_PASSWORD", self.postgres_password),
            ("CROSSREF_CONTACT_EMAIL", self.crossref_contact_email),
            ("OPENALEX_API_KEY", self.openalex_api_key),
            ("AUDIT_IP_HASH_KEY", self.audit_ip_hash_key.get_secret_value()),
        ):
            if value or os.environ.get(name):
                raise ValueError(f"{name} must not be set directly in production")
        if not self.crossref_base_url.startswith("https://"):
            raise ValueError("CROSSREF_BASE_URL must use HTTPS in production")
        if self.openalex_base_url != "https://api.openalex.org":
            raise ValueError("OPENALEX_BASE_URL must use the approved HTTPS host in production")
        if self.arxiv_oai_base_url != "https://oaipmh.arxiv.org/oai":
            raise ValueError("ARXIV_OAI_BASE_URL must use the approved HTTPS host in production")
        if self.arxiv_abs_base_url != "https://arxiv.org/abs":
            raise ValueError("ARXIV_ABS_BASE_URL must use the approved HTTPS host in production")
        if not self.app_domain:
            raise ValueError("APP_DOMAIN is required in production")
        expected_origin = f"https://{self.app_domain}"
        if self.deployment_mode == "staging":
            expected_origin += f":{self.https_port}"
            if self.app_domain != "paper-daily.localhost":
                raise ValueError("APP_DOMAIN must use the staging hostname")
        else:
            if self.https_port != 443:
                raise ValueError("HTTPS_PORT must be 443 in server mode")
            if self._is_local_domain(self.app_domain):
                raise ValueError("APP_DOMAIN must use a real hostname in server mode")
        if self.allowed_origins != [expected_origin]:
            raise ValueError("ALLOWED_ORIGINS must match the production HTTPS origin")
        expected_hosts = [self.app_domain, "api"]
        if self.trusted_hosts != expected_hosts:
            raise ValueError("TRUSTED_HOSTS must match the production domain and API service")
        for variable, path in (
            ("POSTGRES_PASSWORD_FILE", self.postgres_password_file),
            ("CROSSREF_CONTACT_EMAIL_FILE", self.crossref_contact_email_file),
            ("OPENALEX_API_KEY_FILE", self.openalex_api_key_file),
            ("AUDIT_IP_HASH_KEY_FILE", self.audit_ip_hash_key_file),
        ):
            require_production_secret_path(variable, path)

    def _load_production_secrets(self) -> None:
        try:
            password = read_secret_file("POSTGRES_PASSWORD_FILE", self.postgres_password_file)
            contact = read_secret_file(
                "CROSSREF_CONTACT_EMAIL_FILE", self.crossref_contact_email_file
            )
            api_key = read_secret_file("OPENALEX_API_KEY_FILE", self.openalex_api_key_file)
            audit_key = read_secret_file("AUDIT_IP_HASH_KEY_FILE", self.audit_ip_hash_key_file)
        except SecretFileError as exc:
            raise ValueError(str(exc)) from exc
        assert password is not None and contact is not None and api_key is not None
        assert audit_key is not None
        self.database_url = build_postgres_url(
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
            user=self.postgres_user,
            password=password,
        )
        self.crossref_contact_email = self._validated_email(contact)
        self.openalex_api_key = api_key
        self.audit_ip_hash_key = SecretStr(audit_key)
        if len(audit_key.encode("utf-8")) < 32:
            raise ValueError("AUDIT_IP_HASH_KEY_FILE must contain at least 32 bytes")

    @staticmethod
    def _validated_email(value: str) -> str:
        try:
            return validate_email(value.strip(), check_deliverability=False).normalized
        except EmailNotValidError as exc:
            raise ValueError("CROSSREF_CONTACT_EMAIL must be a valid email address") from exc

    @staticmethod
    def _is_local_domain(value: str) -> bool:
        lowered = value.casefold()
        return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".localhost")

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
