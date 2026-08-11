import asyncio
from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.dependencies.database import DBSessionDep, RedisDep, SettingsDep
from app.services.metrics import render_prometheus_metrics

router = APIRouter(tags=["health"])


class LiveResponse(BaseModel):
    status: Literal["live"]


class ComponentStatus(BaseModel):
    database: Literal["ready", "unavailable"]
    redis: Literal["ready", "unavailable"]


class ReadyResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    components: ComponentStatus


async def _check_database(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))


async def _check_redis(redis_client: Redis) -> None:
    await redis_client.ping()


@router.get("/health/live", response_model=LiveResponse)
async def live() -> LiveResponse:
    return LiveResponse(status="live")


@router.get("/metrics", include_in_schema=False)
async def metrics(
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> Response:
    if not settings.metrics_enabled:
        return Response(status_code=404)
    body = await render_prometheus_metrics(db, redis)
    return PlainTextResponse(
        body,
        media_type="text/plain; version=0.0.4",
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/health/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ReadyResponse}},
)
async def ready(request: Request) -> ReadyResponse | JSONResponse:
    timeout = request.app.state.settings.dependency_timeout_seconds
    checks = await asyncio.gather(
        asyncio.wait_for(_check_database(request.app.state.db_engine), timeout),
        asyncio.wait_for(_check_redis(request.app.state.redis), timeout),
        return_exceptions=True,
    )
    components = ComponentStatus(
        database="unavailable" if isinstance(checks[0], BaseException) else "ready",
        redis="unavailable" if isinstance(checks[1], BaseException) else "ready",
    )
    if components.database == "ready" and components.redis == "ready":
        return ReadyResponse(status="ready", components=components)
    payload = ReadyResponse(status="not_ready", components=components)
    return JSONResponse(status_code=503, content=payload.model_dump())
