from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app


def make_settings() -> Settings:
    return Settings(
        app_name="Paper Daily Test API",
        app_version="0.1.0-test",
        environment="test",
        database_url="postgresql+psycopg://paper_daily:test-only@127.0.0.1:1/paper_daily",
        redis_url="redis://127.0.0.1:1/2",
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        dependency_timeout_seconds=0.1,
    )


async def test_live_and_system_info_are_safe() -> None:
    app = create_app(make_settings())
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            live_response = await client.get(
                "/health/live", headers={"x-request-id": "test-request"}
            )
            info_response = await client.get("/api/v1/system/info")

    assert live_response.status_code == 200
    assert live_response.json() == {"status": "live"}
    assert live_response.headers["x-request-id"] == "test-request"
    assert info_response.json() == {
        "name": "Paper Daily Test API",
        "version": "0.1.0-test",
        "environment": "test",
    }
    assert "database" not in info_response.text.lower()


async def test_internal_metrics_degrade_without_leaking_dependencies() -> None:
    app = create_app(make_settings())
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            response = await client.get("/metrics")

    assert response.status_code == 200
    assert "paper_daily_metrics_dependency_up" in response.text
    assert 'dependency="database"} 0' in response.text
    assert 'dependency="redis"} 0' in response.text
    assert "test-only" not in response.text
    assert "127.0.0.1" not in response.text


async def test_readiness_fails_without_leaking_connections() -> None:
    app = create_app(make_settings())
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "components": {"database": "unavailable", "redis": "unavailable"},
    }
    assert "test-only" not in response.text
