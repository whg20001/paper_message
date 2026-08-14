import json
import logging
from typing import Any, cast

import pytest
from pydantic import ValidationError
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.logging import (
    JsonFormatter,
    correlation_id_context,
    request_id_context,
    task_id_context,
)
from app.core.metrics import (
    classify_source_error,
    read_metric_counters,
    record_http_request,
    record_source_poll,
    record_source_retry,
)
from app.tasks.celery_app import (
    _clear_task_log_context,
    _set_task_log_context,
    celery_app,
    dispatch_task,
)


class _FakeRedis:
    def __init__(self) -> None:
        self.hashes: dict[str, dict[str, int]] = {}

    async def hincrby(self, key: str, field: str, increment: int) -> int:
        values = self.hashes.setdefault(key, {})
        values[field] = values.get(field, 0) + increment
        return values[field]

    async def hgetall(self, key: str) -> dict[str, int]:
        return self.hashes.get(key, {})


def _redis() -> Redis:
    return cast(Redis, cast(Any, _FakeRedis()))


def test_source_resilience_settings_are_bounded() -> None:
    settings = Settings()
    assert settings.source_circuit_error_threshold == 5
    assert settings.source_circuit_cooldown_seconds == 900
    assert settings.source_stale_recovery_seconds == 600
    assert settings.metrics_enabled is True
    with pytest.raises(ValidationError):
        Settings(source_circuit_error_threshold=1)
    with pytest.raises(ValidationError):
        Settings(source_circuit_cooldown_seconds=30)
    with pytest.raises(ValidationError):
        Settings(source_global_failure_threshold=101)


async def test_metrics_use_bounded_labels_without_sensitive_values() -> None:
    redis = _redis()
    await record_http_request(
        redis,
        method="GET",
        route="/api/v1/subscriptions/{subscription_id}",
        status_code=200,
    )
    await record_source_poll(redis, source="Crossref", outcome="completed")
    await record_source_poll(redis, source="attacker-source", outcome="custom-outcome")
    await record_source_retry(
        redis,
        source="arxiv",
        error_code="arxiv_rate_limited_contact@example.test",
    )
    counters = await read_metric_counters(redis)

    serialized = str(counters)
    assert "contact@example.test" not in serialized
    assert "crossref|completed" in counters["source_poll"]
    assert "unknown|failed" in counters["source_poll"]
    assert "arxiv|rate_limited" in counters["source_retry"]
    assert classify_source_error("source_timeout") == "timeout"
    assert classify_source_error("request timed out") == "timeout"
    assert classify_source_error("service unavailable") == "network"
    assert classify_source_error("malformed_xml") == "protocol"


def test_json_logging_carries_request_task_and_correlation_context() -> None:
    request_token = request_id_context.set("request-safe")
    task_token = task_id_context.set("task-safe")
    correlation_token = correlation_id_context.set("correlation-safe")
    try:
        record = logging.LogRecord(
            "phase04a",
            logging.INFO,
            __file__,
            1,
            "safe event",
            (),
            None,
        )
        payload = json.loads(JsonFormatter().format(record))
    finally:
        correlation_id_context.reset(correlation_token)
        task_id_context.reset(task_token)
        request_id_context.reset(request_token)

    assert payload["request_id"] == "request-safe"
    assert payload["task_id"] == "task-safe"
    assert payload["correlation_id"] == "correlation-safe"


def test_task_signal_accepts_only_safe_correlation_headers() -> None:
    class Request:
        headers = {"correlation_id": "opaque-parent-456"}

    class Task:
        request = Request()

    _set_task_log_context(task_id="opaque-task-789", task=Task())
    try:
        assert task_id_context.get() == "opaque-task-789"
        assert correlation_id_context.get() == "opaque-parent-456"
        Task.request.headers = {"correlation_id": "query=user@example.test"}
        _set_task_log_context(task_id="opaque-task-789", task=Task())
        assert correlation_id_context.get() == "opaque-task-789"
    finally:
        _clear_task_log_context()


def test_task_dispatch_propagates_only_safe_opaque_correlation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[dict[str, object]] = []
    monkeypatch.setattr(
        celery_app,
        "send_task",
        lambda name, **kwargs: sent.append({"name": name, **kwargs}),
    )
    safe_token = correlation_id_context.set("opaque-correlation-123")
    try:
        dispatch_task("source.poll", args=[7])
    finally:
        correlation_id_context.reset(safe_token)
    assert sent[-1]["headers"] == {"correlation_id": "opaque-correlation-123"}

    unsafe_token = correlation_id_context.set("query=user@example.test")
    request_token = request_id_context.set("-")
    task_token = task_id_context.set("-")
    try:
        dispatch_task("source.poll", args=[8])
    finally:
        task_id_context.reset(task_token)
        request_id_context.reset(request_token)
        correlation_id_context.reset(unsafe_token)
    assert sent[-1]["headers"] is None
