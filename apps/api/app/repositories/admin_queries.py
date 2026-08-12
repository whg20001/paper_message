import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.journal import Journal
from app.models.recovery_request import RecoveryRequest
from app.models.source_run_failure import SourceRunFailure
from app.models.source_watch import SourceCheckpoint, SourceWatch
from app.models.task_failure import TaskFailure


@dataclass(frozen=True, slots=True)
class AdminWatchView:
    id: int
    source: str
    watch_type: str
    scope_label: str
    enabled: bool
    state: str
    pause_reason_code: str | None
    poll_interval_seconds: int
    next_run_at: datetime
    last_attempt_at: datetime | None
    last_success_at: datetime | None
    consecutive_errors: int
    last_error_code: str | None


@dataclass(frozen=True, slots=True)
class AdminWatchPage:
    total: int
    items: list[AdminWatchView]


@dataclass(frozen=True, slots=True)
class AdminFailureView:
    id: int
    kind: str
    source: str
    error_code: str
    status: str
    retryable: bool
    attempt_count: int
    occurred_at: datetime
    source_watch_id: int | None
    recovery_request_id: uuid.UUID | None
    recovery_status: str | None


@dataclass(frozen=True, slots=True)
class AdminFailurePage:
    total: int
    items: list[AdminFailureView]


async def list_admin_watches(
    db: AsyncSession,
    *,
    source: str | None,
    state: str | None,
    limit: int,
    offset: int,
) -> AdminWatchPage:
    predicates = []
    if source is not None:
        predicates.append(SourceWatch.source_platform == source)
    if state == "disabled":
        predicates.append(SourceWatch.enabled.is_(False))
    elif state == "active":
        predicates.extend([SourceWatch.enabled.is_(True), SourceWatch.paused_at.is_(None)])
    elif state == "manual_paused":
        predicates.extend(
            [SourceWatch.enabled.is_(True), SourceWatch.pause_reason_code == "admin_manual"]
        )
    elif state == "automatic_paused":
        predicates.extend(
            [
                SourceWatch.enabled.is_(True),
                SourceWatch.paused_at.is_not(None),
                SourceWatch.pause_reason_code != "admin_manual",
            ]
        )
    total = int(
        await db.scalar(select(func.count()).select_from(SourceWatch).where(*predicates)) or 0
    )
    rows = (
        await db.execute(
            select(SourceWatch, SourceCheckpoint, Journal.display_name)
            .join(SourceCheckpoint, SourceCheckpoint.source_watch_id == SourceWatch.id)
            .outerjoin(Journal, Journal.id == SourceWatch.journal_id)
            .where(*predicates)
            .order_by(SourceWatch.updated_at.desc(), SourceWatch.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    items = []
    for watch, checkpoint, journal_name in rows:
        items.append(
            AdminWatchView(
                id=watch.id,
                source=watch.source_platform,
                watch_type=watch.watch_type,
                scope_label=_scope_label(watch, journal_name),
                enabled=watch.enabled,
                state=_watch_state(watch),
                pause_reason_code=watch.pause_reason_code,
                poll_interval_seconds=watch.poll_interval_seconds,
                next_run_at=watch.next_run_at,
                last_attempt_at=checkpoint.last_attempt_at,
                last_success_at=checkpoint.last_success_at,
                consecutive_errors=checkpoint.consecutive_errors,
                last_error_code=checkpoint.last_error_code,
            )
        )
    return AdminWatchPage(total=total, items=items)


async def list_admin_failures(
    db: AsyncSession,
    *,
    kind: str | None,
    status: str | None,
    source: str | None,
    limit: int,
    offset: int,
) -> AdminFailurePage:
    record_items: list[AdminFailureView] = []
    source_items: list[AdminFailureView] = []
    record_total = 0
    source_total = 0
    fetch_limit = offset + limit

    if kind in {None, "record_rejection"} and status in {None, "open"}:
        record_predicates = []
        if source is not None:
            record_predicates.append(SourceWatch.source_platform == source)
        record_total = int(
            await db.scalar(
                select(func.count())
                .select_from(TaskFailure)
                .outerjoin(SourceWatch, SourceWatch.id == TaskFailure.source_watch_id)
                .where(*record_predicates)
            )
            or 0
        )
        record_rows = (
            await db.execute(
                select(TaskFailure, SourceWatch.source_platform)
                .outerjoin(SourceWatch, SourceWatch.id == TaskFailure.source_watch_id)
                .where(*record_predicates)
                .order_by(TaskFailure.created_at.desc(), TaskFailure.id.desc())
                .limit(fetch_limit)
            )
        ).all()
        record_items = [
            AdminFailureView(
                id=failure.id,
                kind="record_rejection",
                source=platform or "unknown",
                error_code=failure.error_code,
                status="open",
                retryable=False,
                attempt_count=failure.attempt_count,
                occurred_at=failure.created_at,
                source_watch_id=failure.source_watch_id,
                recovery_request_id=None,
                recovery_status=None,
            )
            for failure, platform in record_rows
        ]

    if kind in {None, "source_run"}:
        source_predicates = []
        if source is not None:
            source_predicates.append(SourceRunFailure.source_platform == source)
        if status is not None:
            source_predicates.append(SourceRunFailure.status == status)
        source_total = int(
            await db.scalar(
                select(func.count()).select_from(SourceRunFailure).where(*source_predicates)
            )
            or 0
        )
        source_rows = (
            await db.execute(
                select(SourceRunFailure, RecoveryRequest)
                .outerjoin(
                    RecoveryRequest,
                    (RecoveryRequest.source_run_failure_id == SourceRunFailure.id)
                    & RecoveryRequest.status.in_(("pending", "dispatched")),
                )
                .where(*source_predicates)
                .order_by(SourceRunFailure.last_failed_at.desc(), SourceRunFailure.id.desc())
                .limit(fetch_limit)
            )
        ).all()
        source_items = [
            AdminFailureView(
                id=failure.id,
                kind="source_run",
                source=failure.source_platform,
                error_code=failure.error_code,
                status=failure.status,
                retryable=failure.retryable,
                attempt_count=failure.attempt_count,
                occurred_at=failure.last_failed_at,
                source_watch_id=failure.source_watch_id,
                recovery_request_id=recovery.id if recovery is not None else None,
                recovery_status=recovery.status if recovery is not None else None,
            )
            for failure, recovery in source_rows
        ]

    merged = sorted(
        [*record_items, *source_items],
        key=lambda item: (item.occurred_at, item.id),
        reverse=True,
    )
    return AdminFailurePage(
        total=record_total + source_total,
        items=merged[offset : offset + limit],
    )


def _watch_state(watch: SourceWatch) -> str:
    if not watch.enabled:
        return "disabled"
    if watch.pause_reason_code == "admin_manual":
        return "manual_paused"
    if watch.paused_at is not None:
        return "automatic_paused"
    return "active"


def _scope_label(watch: SourceWatch, journal_name: str | None) -> str:
    if watch.watch_type == "journal":
        return journal_name or "Journal watch"
    prefix = "category:"
    if watch.condition_key.startswith(prefix):
        value = watch.condition_key.removeprefix(prefix)
        if (
            value
            and len(value) <= 32
            and all(character.isalnum() or character in ".-" for character in value)
        ):
            return value
    return "Category watch"
