import asyncio
from collections import Counter
from datetime import UTC, datetime

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import normalize_source, read_metric_counters
from app.models.source_run_failure import SourceRunFailure
from app.models.source_watch import SourceWatch
from app.models.task_failure import TaskFailure


async def render_prometheus_metrics(db: AsyncSession, redis: Redis) -> str:
    lines = [
        "# TYPE paper_daily_metrics_dependency_up gauge",
        "# TYPE paper_daily_http_requests_total counter",
        "# TYPE paper_daily_source_poll_total counter",
        "# TYPE paper_daily_source_retry_total counter",
        "# TYPE paper_daily_source_circuit_open gauge",
        "# TYPE paper_daily_source_watch_state gauge",
        "# TYPE paper_daily_task_failure_open_total gauge",
    ]
    watch_states: Counter[tuple[str, str]] = Counter()
    open_circuits: Counter[str] = Counter()
    open_failures: Counter[str] = Counter()
    database_up = 1
    try:
        now = datetime.now(UTC)
        watch_rows = (
            await asyncio.wait_for(
                db.execute(
                    select(
                        SourceWatch.source_platform,
                        SourceWatch.enabled,
                        SourceWatch.paused_at,
                        SourceWatch.resume_at,
                        SourceWatch.pause_reason_code,
                    )
                ),
                timeout=1.0,
            )
        ).all()
        for source, enabled, paused_at, resume_at, pause_reason_code in watch_rows:
            normalized_source = normalize_source(source)
            actively_paused = bool(
                enabled and paused_at is not None and (resume_at is None or resume_at > now)
            )
            if not enabled:
                state = "disabled"
            elif actively_paused:
                state = "paused"
                if pause_reason_code in {"watch_error_threshold", "source_global_circuit"}:
                    open_circuits[normalized_source] += 1
            else:
                state = "enabled"
            watch_states[(normalized_source, state)] += 1
        failure_rows = (
            await asyncio.wait_for(
                db.execute(
                    select(SourceWatch.source_platform, func.count(TaskFailure.id))
                    .select_from(TaskFailure)
                    .outerjoin(SourceWatch, SourceWatch.id == TaskFailure.source_watch_id)
                    .group_by(SourceWatch.source_platform)
                ),
                timeout=1.0,
            )
        ).all()
        for source, count in failure_rows:
            open_failures[normalize_source(source or "unknown")] += int(count)
        source_failure_rows = (
            await asyncio.wait_for(
                db.execute(
                    select(SourceRunFailure.source_platform, func.count(SourceRunFailure.id))
                    .where(SourceRunFailure.status != "resolved")
                    .group_by(SourceRunFailure.source_platform)
                ),
                timeout=1.0,
            )
        ).all()
        for source, count in source_failure_rows:
            open_failures[normalize_source(source)] += int(count)
    except (SQLAlchemyError, TimeoutError):
        await db.rollback()
        database_up = 0

    lines.append(f'paper_daily_metrics_dependency_up{{dependency="database"}} {database_up}')
    for (source, state), count in sorted(watch_states.items()):
        lines.append(f'paper_daily_source_watch_state{{source="{source}",state="{state}"}} {count}')
    for source, count in sorted(open_circuits.items()):
        lines.append(f'paper_daily_source_circuit_open{{source="{source}"}} {count}')
    for source, count in sorted(open_failures.items()):
        lines.append(f'paper_daily_task_failure_open_total{{source="{source}"}} {count}')

    redis_up = 1
    try:
        async with asyncio.timeout(0.5):
            await redis.ping()
        counters = await read_metric_counters(redis)
    except (RedisError, TimeoutError):
        redis_up = 0
        counters = {}
    lines.append(f'paper_daily_metrics_dependency_up{{dependency="redis"}} {redis_up}')
    for field, count in sorted(counters.get("http", {}).items()):
        parts = field.split("|", 2)
        if len(parts) != 3:
            continue
        method, route, status_class = parts
        lines.append(
            "paper_daily_http_requests_total"
            f'{{method="{_escape(method)}",route="{_escape(route)}",'
            f'status_class="{_escape(status_class)}"}} {count}'
        )
    for field, count in sorted(counters.get("source_poll", {}).items()):
        parts = field.split("|", 1)
        if len(parts) != 2:
            continue
        source, outcome = parts
        lines.append(
            "paper_daily_source_poll_total"
            f'{{source="{_escape(source)}",outcome="{_escape(outcome)}"}} {count}'
        )
    for field, count in sorted(counters.get("source_retry", {}).items()):
        parts = field.split("|", 1)
        if len(parts) != 2:
            continue
        source, error_class = parts
        lines.append(
            "paper_daily_source_retry_total"
            f'{{source="{_escape(source)}",error_class="{_escape(error_class)}"}} {count}'
        )
    return "\n".join(lines) + "\n"


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
