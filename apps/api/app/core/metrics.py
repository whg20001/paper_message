import asyncio
import logging
from collections.abc import Awaitable, Mapping
from typing import Any, cast

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

_HTTP_COUNTER_KEY = "metrics:http-requests-total"
_SOURCE_POLL_COUNTER_KEY = "metrics:source-poll-total"
_SOURCE_RETRY_COUNTER_KEY = "metrics:source-retry-total"
_SEPARATOR = "|"
_SOURCES = {"crossref", "openalex", "arxiv", "unknown"}
_POLL_OUTCOMES = {
    "completed",
    "disabled",
    "failed",
    "inactive",
    "locked",
    "partial",
    "paused",
    "retry",
}
_RETRY_CLASSES = {
    "configuration",
    "network",
    "protocol",
    "quota",
    "rate_limited",
    "timeout",
    "unexpected",
}
_HTTP_METHODS = {"GET", "POST", "PATCH", "DELETE", "OPTIONS", "HEAD"}


def normalize_source(value: str) -> str:
    normalized = value.casefold()
    return normalized if normalized in _SOURCES else "unknown"


def normalize_poll_outcome(value: str) -> str:
    normalized = value.casefold()
    return normalized if normalized in _POLL_OUTCOMES else "failed"


def classify_source_error(code: str) -> str:
    normalized = code.casefold()
    if "rate" in normalized or "429" in normalized:
        return "rate_limited"
    if "timeout" in normalized or "timed out" in normalized:
        return "timeout"
    if "quota" in normalized or "capacity" in normalized or "plan" in normalized:
        return "quota"
    if "network" in normalized or "connection" in normalized or "unavailable" in normalized:
        return "network"
    if "protocol" in normalized or "xml" in normalized or "malformed" in normalized:
        return "protocol"
    if "configuration" in normalized or "catalog" in normalized or "blocked" in normalized:
        return "configuration"
    return "unexpected"


async def record_http_request(
    redis: Redis,
    *,
    method: str,
    route: str,
    status_code: int,
) -> None:
    normalized_method = method.upper()
    if normalized_method not in _HTTP_METHODS:
        normalized_method = "OTHER"
    normalized_route = route if route.startswith("/") and len(route) <= 200 else "unmatched"
    status_class = f"{max(1, min(5, status_code // 100))}xx"
    await _increment(redis, _HTTP_COUNTER_KEY, normalized_method, normalized_route, status_class)


async def record_source_poll(redis: Redis, *, source: str, outcome: str) -> None:
    await _increment(
        redis,
        _SOURCE_POLL_COUNTER_KEY,
        normalize_source(source),
        normalize_poll_outcome(outcome),
    )


async def record_source_retry(redis: Redis, *, source: str, error_code: str) -> None:
    retry_class = classify_source_error(error_code)
    if retry_class not in _RETRY_CLASSES:
        retry_class = "unexpected"
    await _increment(redis, _SOURCE_RETRY_COUNTER_KEY, normalize_source(source), retry_class)


async def read_metric_counters(redis: Redis) -> dict[str, Mapping[str, int]]:
    result: dict[str, Mapping[str, int]] = {}
    try:
        for metric_name, key in (
            ("http", _HTTP_COUNTER_KEY),
            ("source_poll", _SOURCE_POLL_COUNTER_KEY),
            ("source_retry", _SOURCE_RETRY_COUNTER_KEY),
        ):
            pending_values = cast(Awaitable[dict[Any, Any]], redis.hgetall(key))
            values = await asyncio.wait_for(pending_values, timeout=0.25)
            result[metric_name] = {
                _as_text(field): int(_as_text(value)) for field, value in values.items()
            }
    except (RedisError, TimeoutError, TypeError, ValueError):
        logger.warning("Metrics counter read failed")
        return {}
    return result


async def _increment(redis: Redis, key: str, *parts: str) -> None:
    field = _SEPARATOR.join(parts)
    try:
        pending_increment = cast(Awaitable[int], redis.hincrby(key, field, 1))
        await asyncio.wait_for(pending_increment, timeout=0.1)
    except (RedisError, TimeoutError):
        logger.warning("Metrics counter update failed")


def _as_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)
