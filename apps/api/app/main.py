from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.database import create_database_engine, create_session_factory
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    RequestBodyLimitMiddleware,
    RequestIdContextMiddleware,
    RequestMetricsMiddleware,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(active_settings.log_level)
        engine = create_database_engine(active_settings.database_url)
        redis_client = Redis.from_url(active_settings.redis_url, decode_responses=True)
        app.state.settings = active_settings
        app.state.db_engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.redis = redis_client
        yield
        await redis_client.aclose()
        await engine.dispose()

    app = FastAPI(
        title=active_settings.app_name,
        version=active_settings.app_version,
        docs_url="/api/docs" if active_settings.environment != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = active_settings
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=active_settings.trusted_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "accept",
            "content-type",
            "idempotency-key",
            "x-request-id",
            "x-csrf-token",
        ],
    )
    app.add_middleware(
        RequestBodyLimitMiddleware,
        maximum_bytes=active_settings.request_body_max_bytes,
    )
    app.add_middleware(RequestMetricsMiddleware)
    app.add_middleware(RequestIdContextMiddleware)
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(api_router)
    return app


app = create_app()
