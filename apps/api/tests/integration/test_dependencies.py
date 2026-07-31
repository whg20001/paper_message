import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import Settings
from app.core.database import create_database_engine
from app.main import create_app

pytestmark = pytest.mark.integration


async def test_readiness_with_real_dependencies() -> None:
    app = create_app(Settings())
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as client:
            response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


async def test_foundational_tables_exist() -> None:
    settings = Settings()
    engine = create_database_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname='public' AND tablename IN ('users', 'user_sessions')"
                )
            )
            assert {row[0] for row in result} == {"users", "user_sessions"}
    finally:
        await engine.dispose()
