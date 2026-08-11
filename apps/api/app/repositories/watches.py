from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.journal import Journal
from app.models.source_watch import SourceCheckpoint, SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription
from app.security.sessions import utc_now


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


async def claim_due_watch_ids(db: AsyncSession, *, limit: int = 100) -> list[int]:
    now = utc_now()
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
                .where(SourceWatch.enabled.is_(True), SourceWatch.next_run_at <= now)
                .order_by(SourceWatch.next_run_at)
                .with_for_update(skip_locked=True)
                .limit(limit)
            )
        ).all()
    )
    for watch in watches:
        watch.next_run_at = now + timedelta(seconds=60)
    await db.commit()
    return [watch.id for watch in watches]


async def get_watch_context(db: AsyncSession, watch_id: int) -> WatchContext | None:
    row = (
        await db.execute(
            select(SourceWatch, Journal, SourceCheckpoint)
            .outerjoin(Journal, Journal.id == SourceWatch.journal_id)
            .join(SourceCheckpoint, SourceCheckpoint.source_watch_id == SourceWatch.id)
            .where(SourceWatch.id == watch_id, SourceWatch.enabled.is_(True))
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
    _mark_success(context, now=now)
    if window.until_date < now.date():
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
    _mark_success(context, now=now)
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
    _mark_success(context, now=now)
    await db.commit()


async def record_watch_error(
    db: AsyncSession,
    *,
    context: WatchContext,
    code: str,
    message: str,
    disable: bool = False,
    schedule_next: bool = False,
) -> None:
    context.checkpoint.consecutive_errors += 1
    context.checkpoint.last_error_code = code[:64]
    context.checkpoint.last_error_message = message[:255]
    if disable:
        context.watch.enabled = False
    elif schedule_next:
        context.watch.next_run_at = utc_now() + timedelta(
            seconds=context.watch.poll_interval_seconds
        )
    await db.commit()


def _mark_success(context: WatchContext, *, now: datetime) -> None:
    context.checkpoint.last_success_at = now
    context.checkpoint.consecutive_errors = 0
    context.checkpoint.last_error_code = None
    context.checkpoint.last_error_message = None
    context.watch.next_run_at = now + timedelta(seconds=context.watch.poll_interval_seconds)
