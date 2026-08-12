import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.main import create_app
from app.models.admin_command import AdminCommand
from app.models.audit_log import AuditLog
from app.models.correction_request import CorrectionRequest
from app.models.source_watch import SourceWatch
from app.models.subscription import Subscription
from app.models.user import User, UserSession

pytestmark = pytest.mark.integration


async def _counts(settings: Settings) -> dict[str, int]:
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            return {
                "users": int(await db.scalar(select(func.count()).select_from(User)) or 0),
                "sessions": int(
                    await db.scalar(select(func.count()).select_from(UserSession)) or 0
                ),
                "audit": int(await db.scalar(select(func.count()).select_from(AuditLog)) or 0),
                "commands": int(
                    await db.scalar(select(func.count()).select_from(AdminCommand)) or 0
                ),
                "corrections": int(
                    await db.scalar(select(func.count()).select_from(CorrectionRequest)) or 0
                ),
                "subscriptions": int(
                    await db.scalar(select(func.count()).select_from(Subscription)) or 0
                ),
                "watches": int(await db.scalar(select(func.count()).select_from(SourceWatch)) or 0),
            }
    finally:
        await engine.dispose()


async def test_oversized_requests_create_zero_protected_domain_rows() -> None:
    settings = Settings(request_body_max_bytes=65536)
    before = await _counts(settings)
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://api") as client:
            for path in (
                "/api/v1/auth/register",
                "/api/v1/auth/login",
                "/api/v1/corrections",
                "/api/v1/subscriptions",
                "/api/v1/admin/source-watches/1/pause",
            ):
                response = await client.post(
                    path,
                    content=b"x" * 65537,
                    headers={"content-type": "application/json"},
                )
                assert response.status_code == 413
                assert response.json()["error"]["code"] == "request_too_large"
                assert response.headers["x-request-id"]
    assert await _counts(settings) == before


async def test_exact_boundary_reaches_route_validation_without_mutation() -> None:
    settings = Settings(request_body_max_bytes=65536)
    before = await _counts(settings)
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as client:
            response = await client.post(
                "/api/v1/auth/register",
                content=b" " * 65536,
                headers={"content-type": "application/json"},
            )
    assert response.status_code in {400, 422}
    assert response.status_code != 413
    assert await _counts(settings) == before


async def test_internal_metrics_contract_remains_available() -> None:
    settings = Settings(metrics_enabled=True)
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as client:
            response = await client.get("/metrics")
    assert response.status_code == 200
    required = {
        "paper_daily_http_requests_total",
        "paper_daily_source_poll_total",
        "paper_daily_source_retry_total",
        "paper_daily_source_circuit_open",
        "paper_daily_source_watch_state",
        "paper_daily_task_failure_open_total",
    }
    for name in required:
        assert name in response.text
    assert "user_id=" not in response.text
    assert "paper_id=" not in response.text


async def test_staging_database_starts_without_enabled_watches() -> None:
    settings = Settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            enabled = await db.scalar(
                select(func.count()).select_from(SourceWatch).where(SourceWatch.enabled.is_(True))
            )
            arxiv = await db.scalar(
                select(func.count())
                .select_from(SourceWatch)
                .where(
                    SourceWatch.enabled.is_(True),
                    SourceWatch.source_platform == "arxiv",
                )
            )
        assert int(enabled or 0) == 0
        assert int(arxiv or 0) == 0
    finally:
        await engine.dispose()
