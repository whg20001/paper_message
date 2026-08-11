from dataclasses import dataclass
from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import CatalogJournal
from app.core.config import Settings
from app.models.journal import JournalISSN
from app.models.source_watch import SourceCheckpoint, SourceWatch
from app.repositories.matches import MatchView, preview_matches, preview_taxonomy_matches
from app.security.sessions import utc_now
from app.services.arxiv_catalog import ArxivCategory, resolve_arxiv_categories
from app.services.matching import MatchFilterSpec
from app.services.watch import (
    ensure_arxiv_category_watches,
    ensure_journal_watches,
    resolve_journal,
)
from app.tasks.celery_app import celery_app


@dataclass(frozen=True, slots=True)
class PreviewSourceStatus:
    platform: str
    state: str
    last_success_at: datetime | None
    code: str | None


@dataclass(frozen=True, slots=True)
class PreprintPreviewResult:
    categories: tuple[ArxivCategory, ...]
    taxonomy_node_ids: tuple[int, ...]
    sync_state: str
    source_states: tuple[PreviewSourceStatus, ...]
    retry_after_seconds: int | None
    candidate_count: int
    matches: tuple[MatchView, ...]


@dataclass(frozen=True, slots=True)
class PreviewResult:
    journal_id: int
    journal_name: str
    canonical_issn: str
    issns: tuple[str, ...]
    sync_state: str
    source_states: tuple[PreviewSourceStatus, ...]
    retry_after_seconds: int | None
    candidate_count: int
    matches: tuple[MatchView, ...]


async def preview_preprint_subscription(
    db: AsyncSession,
    redis: Redis,
    *,
    category_codes: list[str],
    include_keywords: list[str],
    exclude_keywords: list[str],
    daily_item_limit: int,
    settings: Settings,
    match_mode: str = "broad",
) -> PreprintPreviewResult:
    categories = resolve_arxiv_categories(category_codes)
    watches, taxonomy_node_ids = await ensure_arxiv_category_watches(
        db,
        categories=categories,
        settings=settings,
        preview_lease=True,
    )
    await db.commit()
    if settings.arxiv_live_enabled:
        for watch_id in watches.values():
            dispatch_key = f"preview:dispatch:{watch_id}"
            if await redis.set(dispatch_key, "1", ex=60, nx=True):
                celery_app.send_task("source.poll", args=[watch_id])
    spec = MatchFilterSpec(
        include_keywords=tuple(include_keywords),
        exclude_keywords=tuple(exclude_keywords),
        taxonomy_node_ids=tuple(taxonomy_node_ids),
        match_mode=match_mode,
    )
    candidate_count, matches = await preview_taxonomy_matches(
        db,
        taxonomy_node_ids=taxonomy_node_ids,
        spec=spec,
        result_limit=daily_item_limit,
    )
    statuses = await _source_statuses_for_watches(db, watch_ids=list(watches.values()))
    if not settings.arxiv_live_enabled:
        statuses = [
            status
            if status.state == "ready"
            else PreviewSourceStatus(
                platform=status.platform,
                state="failed",
                last_success_at=status.last_success_at,
                code=status.code or "arxiv_configuration",
            )
            for status in statuses
        ]
    state_values = {status.state for status in statuses}
    if statuses and state_values == {"ready"}:
        sync_state = "ready"
    elif statuses and state_values == {"failed"} and candidate_count == 0:
        sync_state = "failed"
    elif "ready" in state_values or candidate_count > 0:
        sync_state = "partial"
    else:
        sync_state = "syncing"
    return PreprintPreviewResult(
        categories=categories,
        taxonomy_node_ids=tuple(taxonomy_node_ids),
        sync_state=sync_state,
        source_states=tuple(statuses),
        retry_after_seconds=None if sync_state in {"ready", "failed"} else 3,
        candidate_count=candidate_count,
        matches=tuple(matches),
    )


async def preview_subscription(
    db: AsyncSession,
    redis: Redis,
    *,
    journal: CatalogJournal,
    spec: MatchFilterSpec,
    daily_item_limit: int,
    settings: Settings,
) -> PreviewResult:
    journal_model = await resolve_journal(db, journal=journal)
    watches = await ensure_journal_watches(
        db,
        journal_id=journal_model.id,
        settings=settings,
        preview_lease=True,
    )
    await db.commit()
    for watch_id in watches.values():
        dispatch_key = f"preview:dispatch:{watch_id}"
        if await redis.set(dispatch_key, "1", ex=60, nx=True):
            celery_app.send_task("source.poll", args=[watch_id])

    candidate_count, matches = await preview_matches(
        db,
        journal_id=journal_model.id,
        spec=spec,
        result_limit=daily_item_limit,
    )
    statuses = await _source_statuses(db, journal_id=journal_model.id)
    state_values = {status.state for status in statuses}
    if state_values == {"ready"} and len(statuses) == 2:
        sync_state = "ready"
    elif state_values == {"failed"} and candidate_count == 0:
        sync_state = "failed"
    elif "ready" in state_values or candidate_count > 0:
        sync_state = "partial"
    else:
        sync_state = "syncing"
    issns = tuple(
        (
            await db.scalars(
                select(JournalISSN.issn)
                .where(JournalISSN.journal_id == journal_model.id)
                .order_by(JournalISSN.issn)
            )
        ).all()
    )
    return PreviewResult(
        journal_id=journal_model.id,
        journal_name=journal_model.display_name,
        canonical_issn=journal_model.canonical_issn,
        issns=issns,
        sync_state=sync_state,
        source_states=tuple(statuses),
        retry_after_seconds=None if sync_state == "ready" else 3,
        candidate_count=candidate_count,
        matches=tuple(matches),
    )


async def _source_statuses_for_watches(
    db: AsyncSession, *, watch_ids: list[int]
) -> list[PreviewSourceStatus]:
    if not watch_ids:
        return []
    rows = [
        (watch, checkpoint)
        for watch, checkpoint in (
            await db.execute(
                select(SourceWatch, SourceCheckpoint)
                .join(SourceCheckpoint, SourceCheckpoint.source_watch_id == SourceWatch.id)
                .where(SourceWatch.id.in_(watch_ids))
                .order_by(SourceWatch.condition_key)
            )
        ).all()
    ]
    return _status_rows(rows)


async def _source_statuses(db: AsyncSession, *, journal_id: int) -> list[PreviewSourceStatus]:
    rows = [
        (watch, checkpoint)
        for watch, checkpoint in (
            await db.execute(
                select(SourceWatch, SourceCheckpoint)
                .join(SourceCheckpoint, SourceCheckpoint.source_watch_id == SourceWatch.id)
                .where(
                    SourceWatch.journal_id == journal_id,
                    SourceWatch.source_platform.in_(["crossref", "openalex"]),
                )
                .order_by(SourceWatch.source_platform)
            )
        ).all()
    ]
    return _status_rows(rows)


def _status_rows(
    rows: list[tuple[SourceWatch, SourceCheckpoint]],
) -> list[PreviewSourceStatus]:
    now = utc_now()
    statuses: list[PreviewSourceStatus] = []
    for watch, checkpoint in rows:
        fresh_until = (
            checkpoint.last_success_at + timedelta(seconds=watch.poll_interval_seconds * 2)
            if checkpoint.last_success_at is not None
            else None
        )
        if fresh_until is not None and fresh_until > now:
            state = "ready"
        elif not watch.enabled and checkpoint.last_error_code:
            state = "failed"
        elif checkpoint.last_error_code in {
            "openalex_configuration",
            "openalex_plan_required",
            "openalex_not_found",
            "openalex_window_capacity",
            "arxiv_configuration",
            "arxiv_protocol",
            "arxiv_category_catalog_drift",
        }:
            state = "failed"
        else:
            state = "syncing"
        statuses.append(
            PreviewSourceStatus(
                platform=watch.source_platform,
                state=state,
                last_success_at=checkpoint.last_success_at,
                code=checkpoint.last_error_code,
            )
        )
    return statuses
