import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.journal import Journal
from app.models.recovery_request import RecoveryRequest
from app.models.source_watch import SourceCheckpoint, SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription
from app.repositories.source_failures import (
    complete_source_recovery,
    reset_stale_recovery_requests,
)
from app.security.sessions import utc_now
from app.services.audit import record_audit_event


@dataclass(slots=True)
class WatchContext:
    watch: SourceWatch
    journal: Journal | None
    checkpoint: SourceCheckpoint


@dataclass(frozen=True, slots=True)
class ArxivWindow:
    from_date: date
    until_date: date


@dataclass(frozen=True, slots=True)
class OpenAlexWindow:
    mode: str
    from_publication_date: date | None
    to_publication_date: date | None
    max_pages: int


@dataclass(frozen=True, slots=True)
class SourceDispatchClaim:
    watch_id: int
    task_id: str
    recovery_request_id: uuid.UUID | None


async def claim_due_watch_ids(
    db: AsyncSession,
    *,
    limit: int = 100,
    claim_lease_seconds: int = 600,
) -> list[int]:
    claims = await claim_due_source_dispatches(
        db,
        limit=limit,
        claim_lease_seconds=claim_lease_seconds,
    )
    return [claim.watch_id for claim in claims]


async def claim_due_source_dispatches(
    db: AsyncSession,
    *,
    limit: int = 100,
    claim_lease_seconds: int = 600,
) -> list[SourceDispatchClaim]:
    now = utc_now()
    await release_expired_source_pauses(db, now=now)
    active_binding = exists(
        select(1)
        .select_from(SubscriptionWatch)
        .join(Subscription, Subscription.id == SubscriptionWatch.subscription_id)
        .where(
            SubscriptionWatch.source_watch_id == SourceWatch.id,
            Subscription.enabled.is_(True),
        )
    )
    await db.execute(
        update(SourceWatch)
        .where(
            SourceWatch.enabled.is_(True),
            ~active_binding,
            (SourceWatch.preview_lease_until.is_(None)) | (SourceWatch.preview_lease_until <= now),
        )
        .values(enabled=False)
    )
    watches = list(
        (
            await db.scalars(
                select(SourceWatch)
                .where(
                    SourceWatch.enabled.is_(True),
                    SourceWatch.paused_at.is_(None),
                    SourceWatch.next_run_at <= now,
                )
                .order_by(SourceWatch.next_run_at)
                .with_for_update(skip_locked=True)
                .limit(limit)
            )
        ).all()
    )
    claims: list[SourceDispatchClaim] = []
    for watch in watches:
        task_id = str(uuid.uuid4())
        recovery = await db.scalar(
            select(RecoveryRequest)
            .where(
                RecoveryRequest.source_watch_id == watch.id,
                RecoveryRequest.status == "pending",
            )
            .order_by(RecoveryRequest.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if recovery is not None:
            recovery.status = "dispatched"
            recovery.blocked_reason = None
            recovery.dispatch_attempt_count += 1
            recovery.last_task_id = task_id
            recovery.last_dispatched_at = now
            await record_audit_event(
                db,
                event_type="source.recovery.dispatched",
                outcome="accepted",
                actor_role="system",
                target_type="recovery_request",
                target_id=str(recovery.id),
                task_id=task_id,
                safe_details={
                    "source": watch.source_platform,
                    "recovery_status": "dispatched",
                },
            )
        watch.next_run_at = now + timedelta(seconds=claim_lease_seconds)
        claims.append(
            SourceDispatchClaim(
                watch_id=watch.id,
                task_id=task_id,
                recovery_request_id=recovery.id if recovery is not None else None,
            )
        )
    await db.commit()
    return claims


async def get_watch_context(db: AsyncSession, watch_id: int) -> WatchContext | None:
    row = (
        await db.execute(
            select(SourceWatch, Journal, SourceCheckpoint)
            .outerjoin(Journal, Journal.id == SourceWatch.journal_id)
            .join(SourceCheckpoint, SourceCheckpoint.source_watch_id == SourceWatch.id)
            .where(
                SourceWatch.id == watch_id,
                SourceWatch.enabled.is_(True),
                SourceWatch.paused_at.is_(None),
            )
        )
    ).one_or_none()
    if row is None:
        return None
    watch, journal, checkpoint = row
    return WatchContext(watch=watch, journal=journal, checkpoint=checkpoint)


async def prepare_arxiv_window(
    db: AsyncSession,
    *,
    context: WatchContext,
    initial_lookback_days: int,
    window_days: int,
) -> ArxivWindow:
    today = utc_now().date()
    checkpoint = context.checkpoint
    checkpoint.last_attempt_at = utc_now()
    if checkpoint.high_water_oai_date is None:
        checkpoint.high_water_oai_date = today - timedelta(days=initial_lookback_days)
    if checkpoint.pending_oai_end_date is None:
        checkpoint.pending_oai_end_date = min(
            checkpoint.high_water_oai_date + timedelta(days=window_days), today
        )
    await db.commit()
    return ArxivWindow(
        from_date=checkpoint.high_water_oai_date,
        until_date=checkpoint.pending_oai_end_date,
    )


async def complete_arxiv_window(
    db: AsyncSession,
    *,
    context: WatchContext,
    window: ArxivWindow,
) -> None:
    now = utc_now()
    checkpoint = context.checkpoint
    checkpoint.high_water_oai_date = window.until_date
    checkpoint.pending_oai_end_date = None
    await _mark_success(db, context, now=now)
    await complete_source_recovery(db, watch_id=context.watch.id)
    if window.until_date < now.date() and context.watch.pause_reason_code != "admin_manual":
        context.watch.next_run_at = now + timedelta(seconds=60)
    await db.commit()


async def prepare_window(db: AsyncSession, checkpoint: SourceCheckpoint) -> datetime:
    if checkpoint.high_water_updated_at is None:
        raise RuntimeError("Crossref checkpoint has no update-time high-water")
    now = utc_now().replace(microsecond=0)
    checkpoint.last_attempt_at = now
    if checkpoint.pending_window_end is None:
        checkpoint.pending_window_end = now
    await db.commit()
    return checkpoint.pending_window_end


async def complete_window(
    db: AsyncSession,
    *,
    context: WatchContext,
    window_end: datetime,
) -> None:
    now = utc_now()
    context.checkpoint.high_water_updated_at = window_end
    context.checkpoint.pending_window_end = None
    await _mark_success(db, context, now=now)
    await complete_source_recovery(db, watch_id=context.watch.id)
    await db.commit()


async def prepare_openalex_window(
    db: AsyncSession,
    *,
    context: WatchContext,
    overlap_days: int,
    bootstrap_max_pages: int,
    incremental_max_pages: int,
    rescan_interval_days: int,
) -> OpenAlexWindow:
    now = utc_now()
    checkpoint = context.checkpoint
    checkpoint.last_attempt_at = now
    rescan_due = (
        checkpoint.bootstrap_complete
        and (
            checkpoint.last_rescan_at is None
            or checkpoint.last_rescan_at <= now - timedelta(days=rescan_interval_days)
        )
        and checkpoint.pending_publication_start is None
    )
    if not checkpoint.bootstrap_complete:
        await db.commit()
        return OpenAlexWindow("bootstrap", None, None, bootstrap_max_pages)
    if rescan_due:
        await db.commit()
        return OpenAlexWindow("rescan", None, None, bootstrap_max_pages)
    if checkpoint.pending_publication_start is None:
        end = now.date()
        high_water = checkpoint.high_water_publication_date or end
        checkpoint.pending_publication_start = high_water - timedelta(days=overlap_days)
        checkpoint.pending_publication_end = end
    await db.commit()
    return OpenAlexWindow(
        "incremental",
        checkpoint.pending_publication_start,
        checkpoint.pending_publication_end,
        incremental_max_pages,
    )


async def complete_openalex_window(
    db: AsyncSession,
    *,
    context: WatchContext,
    window: OpenAlexWindow,
) -> None:
    now = utc_now()
    checkpoint = context.checkpoint
    if window.mode == "incremental":
        if window.to_publication_date is None:
            raise RuntimeError("OpenAlex incremental window is missing its end")
        checkpoint.high_water_publication_date = window.to_publication_date
        checkpoint.pending_publication_start = None
        checkpoint.pending_publication_end = None
    else:
        checkpoint.bootstrap_complete = True
        checkpoint.high_water_publication_date = now.date()
        checkpoint.last_rescan_at = now
    await _mark_success(db, context, now=now)
    await complete_source_recovery(db, watch_id=context.watch.id)
    await db.commit()


async def record_watch_error(
    db: AsyncSession,
    *,
    context: WatchContext,
    code: str,
    message: str,
    disable: bool = False,
    schedule_next: bool = False,
    circuit_error_threshold: int | None = None,
    circuit_cooldown_seconds: int | None = None,
    force_circuit_pause: bool = False,
    pause_reason_code: str = "watch_error_threshold",
) -> None:
    now = utc_now()
    await db.refresh(context.watch, with_for_update=True)
    manual_pause = context.watch.pause_reason_code == "admin_manual"
    context.checkpoint.consecutive_errors += 1
    context.checkpoint.last_error_code = code[:64]
    context.checkpoint.last_error_message = message[:255]
    should_pause = not disable and (
        force_circuit_pause
        or (
            circuit_error_threshold is not None
            and circuit_cooldown_seconds is not None
            and context.checkpoint.consecutive_errors >= circuit_error_threshold
        )
    )
    if disable:
        context.watch.enabled = False
        if not manual_pause:
            context.watch.paused_at = None
            context.watch.resume_at = None
            context.watch.pause_reason_code = None
    elif should_pause and not manual_pause:
        cooldown_seconds = circuit_cooldown_seconds or context.watch.poll_interval_seconds
        context.watch.paused_at = now
        context.watch.resume_at = now + timedelta(seconds=cooldown_seconds)
        context.watch.pause_reason_code = pause_reason_code
        context.watch.next_run_at = context.watch.resume_at
    elif schedule_next and not manual_pause:
        context.watch.next_run_at = now + timedelta(seconds=context.watch.poll_interval_seconds)
    await db.commit()


async def pause_watch_for_circuit(
    db: AsyncSession,
    *,
    context: WatchContext,
    retry_after_seconds: int,
    reason_code: str,
) -> None:
    now = utc_now()
    await db.refresh(context.watch, with_for_update=True)
    if context.watch.pause_reason_code == "admin_manual":
        await db.commit()
        return
    context.watch.paused_at = now
    context.watch.resume_at = now + timedelta(seconds=max(1, retry_after_seconds))
    context.watch.pause_reason_code = reason_code
    context.watch.next_run_at = context.watch.resume_at
    await db.commit()


async def release_expired_source_pauses(
    db: AsyncSession,
    *,
    now: datetime | None = None,
) -> int:
    recovered_at = now or utc_now()
    watches = list(
        (
            await db.scalars(
                select(SourceWatch)
                .where(
                    SourceWatch.enabled.is_(True),
                    SourceWatch.paused_at.is_not(None),
                    SourceWatch.resume_at.is_not(None),
                    SourceWatch.resume_at <= recovered_at,
                )
                .with_for_update(skip_locked=True)
            )
        ).all()
    )
    for watch in watches:
        watch.paused_at = None
        watch.resume_at = None
        watch.pause_reason_code = None
        watch.next_run_at = recovered_at
        checkpoint = await db.scalar(
            select(SourceCheckpoint).where(SourceCheckpoint.source_watch_id == watch.id)
        )
        if checkpoint is not None:
            checkpoint.last_recovered_at = recovered_at
    return len(watches)


async def recover_stale_source_watches(
    db: AsyncSession,
    *,
    stale_after_seconds: int,
) -> dict[str, int]:
    now = utc_now()
    resumed_count = await release_expired_source_pauses(db, now=now)
    recovery_reset_count = await reset_stale_recovery_requests(
        db, stale_after_seconds=stale_after_seconds
    )
    stale_before = now - timedelta(seconds=stale_after_seconds)
    stale_watches = list(
        (
            await db.scalars(
                select(SourceWatch)
                .where(
                    SourceWatch.enabled.is_(True),
                    SourceWatch.paused_at.is_(None),
                    SourceWatch.next_run_at < stale_before,
                )
                .with_for_update(skip_locked=True)
            )
        ).all()
    )
    for watch in stale_watches:
        watch.next_run_at = now
        checkpoint = await db.scalar(
            select(SourceCheckpoint).where(SourceCheckpoint.source_watch_id == watch.id)
        )
        if checkpoint is not None:
            checkpoint.last_recovered_at = now
    await db.commit()
    result = {"resumed": resumed_count, "rescheduled": len(stale_watches)}
    if recovery_reset_count:
        result["recovery_reset"] = recovery_reset_count
    return result


async def _mark_success(
    db: AsyncSession,
    context: WatchContext,
    *,
    now: datetime,
) -> None:
    await db.refresh(context.watch, with_for_update=True)
    context.checkpoint.last_success_at = now
    context.checkpoint.consecutive_errors = 0
    context.checkpoint.last_error_code = None
    context.checkpoint.last_error_message = None
    if context.watch.pause_reason_code == "admin_manual":
        return
    context.watch.paused_at = None
    context.watch.resume_at = None
    context.watch.pause_reason_code = None
    context.watch.next_run_at = now + timedelta(seconds=context.watch.poll_interval_seconds)
