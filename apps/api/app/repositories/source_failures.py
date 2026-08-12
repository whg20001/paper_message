import uuid
from datetime import timedelta
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recovery_request import RecoveryRequest
from app.models.source_run_failure import SourceRunFailure
from app.models.source_watch import SourceWatch
from app.security.sessions import utc_now
from app.services.audit import record_audit_event

ACTIVE_RECOVERY_STATUSES = ("pending", "dispatched")


async def record_terminal_source_failure(
    db: AsyncSession,
    *,
    watch_id: int,
    error_code: str,
    recovery_request_id: uuid.UUID | None,
    retryable: bool = True,
    reason_code: str = "max_retries",
) -> SourceRunFailure | None:
    watch = await db.get(SourceWatch, watch_id)
    if watch is None:
        return None
    now = utc_now()
    failure = await db.scalar(
        select(SourceRunFailure)
        .where(
            SourceRunFailure.source_watch_id == watch_id,
            SourceRunFailure.status != "resolved",
        )
        .with_for_update()
    )
    if failure is None:
        failure = SourceRunFailure(
            source_watch_id=watch_id,
            source_platform=watch.source_platform,
            error_code=error_code[:64],
            status="open",
            retryable=retryable,
            attempt_count=1,
            first_failed_at=now,
            last_failed_at=now,
        )
        db.add(failure)
        await db.flush()
    else:
        failure.error_code = error_code[:64]
        failure.status = "open"
        failure.retryable = retryable
        failure.attempt_count += 1
        failure.last_failed_at = now
        failure.resolved_at = None
    if recovery_request_id is not None:
        recovery = await db.scalar(
            select(RecoveryRequest)
            .where(
                RecoveryRequest.id == recovery_request_id,
                RecoveryRequest.source_watch_id == watch_id,
            )
            .with_for_update()
        )
        if recovery is not None and recovery.status in ACTIVE_RECOVERY_STATUSES:
            recovery.status = "failed"
            recovery.blocked_reason = None
            recovery.failed_at = now
            failure.status = "open"
            await record_audit_event(
                db,
                event_type="source.recovery.failed",
                outcome="failure",
                actor_role="system",
                target_type="recovery_request",
                target_id=str(recovery.id),
                task_id=recovery.last_task_id,
                safe_details={
                    "reason_code": reason_code,
                    "source": watch.source_platform,
                    "recovery_status": "failed",
                },
            )
    await db.commit()
    return failure


async def get_active_recovery_request(
    db: AsyncSession,
    *,
    recovery_request_id: uuid.UUID,
    watch_id: int,
) -> RecoveryRequest | None:
    return cast(
        RecoveryRequest | None,
        await db.scalar(
            select(RecoveryRequest).where(
                RecoveryRequest.id == recovery_request_id,
                RecoveryRequest.source_watch_id == watch_id,
                RecoveryRequest.status.in_(ACTIVE_RECOVERY_STATUSES),
            )
        ),
    )


async def block_recovery_request(
    db: AsyncSession,
    *,
    recovery_request_id: uuid.UUID,
    watch_id: int,
    reason: str,
) -> None:
    recovery = await db.scalar(
        select(RecoveryRequest)
        .where(
            RecoveryRequest.id == recovery_request_id,
            RecoveryRequest.source_watch_id == watch_id,
            RecoveryRequest.status.in_(ACTIVE_RECOVERY_STATUSES),
        )
        .with_for_update()
    )
    if recovery is None:
        return
    watch = await db.get(SourceWatch, watch_id)
    recovery.status = "pending"
    recovery.blocked_reason = reason
    recovery.last_task_id = None
    recovery.last_dispatched_at = None
    await record_audit_event(
        db,
        event_type="source.recovery.blocked",
        outcome="blocked",
        actor_role="system",
        target_type="recovery_request",
        target_id=str(recovery.id),
        safe_details={
            "reason_code": reason,
            "source": watch.source_platform if watch is not None else "unknown",
            "recovery_status": "pending",
        },
    )
    await db.commit()


async def complete_source_recovery(db: AsyncSession, *, watch_id: int) -> None:
    now = utc_now()
    failures = list(
        (
            await db.scalars(
                select(SourceRunFailure)
                .where(
                    SourceRunFailure.source_watch_id == watch_id,
                    SourceRunFailure.status != "resolved",
                )
                .with_for_update()
            )
        ).all()
    )
    for failure in failures:
        failure.status = "resolved"
        failure.resolved_at = now
    recoveries = list(
        (
            await db.scalars(
                select(RecoveryRequest)
                .where(
                    RecoveryRequest.source_watch_id == watch_id,
                    RecoveryRequest.status.in_(ACTIVE_RECOVERY_STATUSES),
                )
                .with_for_update()
            )
        ).all()
    )
    watch = await db.get(SourceWatch, watch_id)
    source = watch.source_platform if watch is not None else "unknown"
    for recovery in recoveries:
        recovery.status = "completed"
        recovery.blocked_reason = None
        recovery.completed_at = now
        await record_audit_event(
            db,
            event_type="source.recovery.completed",
            outcome="success",
            actor_role="system",
            target_type="recovery_request",
            target_id=str(recovery.id),
            task_id=recovery.last_task_id,
            safe_details={"source": source, "recovery_status": "completed"},
        )


async def reset_stale_recovery_requests(
    db: AsyncSession,
    *,
    stale_after_seconds: int,
) -> int:
    now = utc_now()
    stale_before = now - timedelta(seconds=stale_after_seconds)
    recoveries = list(
        (
            await db.scalars(
                select(RecoveryRequest)
                .where(
                    RecoveryRequest.status == "dispatched",
                    RecoveryRequest.last_dispatched_at.is_not(None),
                    RecoveryRequest.last_dispatched_at <= stale_before,
                )
                .with_for_update(skip_locked=True)
            )
        ).all()
    )
    for recovery in recoveries:
        recovery.status = "pending"
        recovery.blocked_reason = "claim_lease"
        recovery.last_task_id = None
        recovery.last_dispatched_at = None
        watch = await db.get(SourceWatch, recovery.source_watch_id)
        if watch is not None:
            watch.next_run_at = now
    return len(recoveries)
