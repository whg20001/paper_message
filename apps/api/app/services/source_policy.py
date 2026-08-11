import asyncio
import logging
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.metrics import normalize_source

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SourceCircuitState:
    is_open: bool
    retry_after_seconds: int


async def get_source_circuit_state(redis: Redis, source: str) -> SourceCircuitState:
    circuit_key, _ = _keys(source)
    try:
        async with asyncio.timeout(0.25):
            remaining = await redis.ttl(circuit_key)
    except (RedisError, TimeoutError):
        logger.warning("Source circuit state read failed")
        return SourceCircuitState(is_open=False, retry_after_seconds=0)
    if remaining > 0:
        return SourceCircuitState(is_open=True, retry_after_seconds=remaining)
    return SourceCircuitState(is_open=False, retry_after_seconds=0)


async def record_source_failure(
    redis: Redis,
    *,
    source: str,
    settings: Settings,
) -> bool:
    circuit_key, failure_key = _keys(source)
    try:
        async with asyncio.timeout(0.5):
            failure_count = await redis.incr(failure_key)
            if failure_count == 1:
                await redis.expire(failure_key, settings.source_global_failure_window_seconds)
            if failure_count >= settings.source_global_failure_threshold:
                await redis.set(
                    circuit_key,
                    "open",
                    ex=settings.source_circuit_cooldown_seconds,
                    nx=True,
                )
                return True
    except (RedisError, TimeoutError):
        logger.warning("Source circuit failure update failed")
    return False


async def record_source_success(redis: Redis, *, source: str) -> None:
    _, failure_key = _keys(source)
    try:
        async with asyncio.timeout(0.25):
            await redis.delete(failure_key)
    except (RedisError, TimeoutError):
        logger.warning("Source circuit success update failed")


def _keys(source: str) -> tuple[str, str]:
    normalized = normalize_source(source)
    return (
        f"source-policy:circuit:{normalized}",
        f"source-policy:failures:{normalized}",
    )
