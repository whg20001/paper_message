import os
from urllib.parse import urlparse

import pytest

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://paper_daily:test-only@127.0.0.1:1/paper_daily"
)
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:1/2")
os.environ.setdefault("CELERY_BROKER_URL", "memory://")
os.environ.setdefault("CELERY_RESULT_BACKEND", "cache+memory://")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DEPENDENCY_TIMEOUT_SECONDS", "0.1")
os.environ.setdefault("AUDIT_IP_HASH_KEY", "test-only-audit-ip-hash-key-32-bytes-minimum")

from app.core.config import Settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def require_isolated_integration_dependencies(
    request: pytest.FixtureRequest,
) -> None:
    integration_selected = any(
        item.get_closest_marker("integration") is not None for item in request.session.items
    )
    if not integration_selected:
        return

    settings = Settings()
    database_name = urlparse(settings.database_url).path.rsplit("/", 1)[-1]
    redis_database = urlparse(settings.redis_url).path.lstrip("/")
    if settings.environment != "test":
        raise RuntimeError("Integration tests require ENVIRONMENT=test")
    if not database_name.endswith("_test"):
        raise RuntimeError("Integration tests require a PostgreSQL database ending in _test")
    if redis_database != "3":
        raise RuntimeError("Integration tests require isolated Redis database 3")
