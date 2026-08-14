from collections.abc import Mapping
from typing import Any

from celery import Celery
from celery.signals import task_postrun, task_prerun

from app.core.config import get_settings
from app.core.logging import (
    correlation_id_context,
    is_safe_correlation_id,
    request_id_context,
    task_id_context,
)

settings = get_settings()
celery_app = Celery(
    "paper_daily",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.system",
        "app.tasks.source",
        "app.tasks.subscription",
        "app.tasks.feed",
        "app.tasks.paper",
        "app.tasks.maintenance",
    ],
)
celery_app.conf.update(
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    broker_transport_options={
        "visibility_timeout": settings.celery_visibility_timeout_seconds,
    },
    result_accept_content=["json"],
    result_expires=3600,
    task_serializer="json",
    result_serializer="json",
    task_soft_time_limit=300,
    task_time_limit=330,
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "dispatch-due-source-watches": {
            "task": "source.dispatch_due",
            "schedule": 60.0,
        },
        "materialize-due-feeds": {
            "task": "feed.materialize_due",
            "schedule": 900.0,
        },
        "recover-stale-source-watches": {
            "task": "source.recover_stale",
            "schedule": 300.0,
        },
    },
)


@task_prerun.connect(weak=False)  # type: ignore[untyped-decorator]
def _set_task_log_context(
    task_id: str | None = None,
    task: object | None = None,
    **_: object,
) -> None:
    safe_task_id = task_id if task_id and is_safe_correlation_id(task_id) else "-"
    task_id_context.set(safe_task_id)
    request_id_context.set("-")
    request = getattr(task, "request", None)
    headers = getattr(request, "headers", None)
    candidate = headers.get("correlation_id", "-") if isinstance(headers, Mapping) else "-"
    safe_candidate = (
        candidate
        if isinstance(candidate, str) and is_safe_correlation_id(candidate)
        else safe_task_id
    )
    correlation_id_context.set(safe_candidate)


@task_postrun.connect(weak=False)  # type: ignore[untyped-decorator]
def _clear_task_log_context(**_: object) -> None:
    request_id_context.set("-")
    task_id_context.set("-")
    correlation_id_context.set("-")


def dispatch_task(
    name: str,
    *,
    args: list[object] | None = None,
    kwargs: dict[str, object] | None = None,
    task_id: str | None = None,
) -> Any:
    correlation_id = correlation_id_context.get()
    if not is_safe_correlation_id(correlation_id) or correlation_id == "-":
        correlation_id = request_id_context.get()
    if not is_safe_correlation_id(correlation_id) or correlation_id == "-":
        correlation_id = task_id_context.get()
    headers = (
        {"correlation_id": correlation_id}
        if is_safe_correlation_id(correlation_id) and correlation_id != "-"
        else None
    )
    safe_task_id = task_id if task_id and is_safe_correlation_id(task_id) else None
    return celery_app.send_task(
        name,
        args=args,
        kwargs=kwargs,
        headers=headers,
        task_id=safe_task_id,
    )
