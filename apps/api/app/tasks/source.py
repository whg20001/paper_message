import asyncio
import secrets
from typing import Any

from celery import Task
from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.arxiv import (
    ArxivCatalogDriftError,
    ArxivClient,
    ArxivConfigurationError,
    ArxivError,
    ArxivProtocolError,
    ArxivRetryableError,
)
from app.adapters.crossref import (
    CrossrefBlockedError,
    CrossrefClient,
    CrossrefError,
    CrossrefRetryableError,
)
from app.adapters.openalex import (
    OpenAlexCapacityError,
    OpenAlexClient,
    OpenAlexConfigurationError,
    OpenAlexError,
    OpenAlexNotFoundError,
    OpenAlexPlanError,
    OpenAlexRetryableError,
    OpenAlexSource,
)
from app.core.config import Settings, get_settings
from app.core.database import create_database_engine, create_session_factory
from app.models.journal import JournalISSN
from app.models.paper_identity import JournalSourceIdentifier
from app.models.source_watch import SubscriptionWatch
from app.models.subscription import Subscription
from app.repositories.watches import (
    WatchContext,
    claim_due_watch_ids,
    complete_arxiv_window,
    complete_openalex_window,
    complete_window,
    get_watch_context,
    prepare_arxiv_window,
    prepare_openalex_window,
    prepare_window,
    record_watch_error,
)
from app.security.sessions import utc_now
from app.services.arxiv_catalog import arxiv_oai_set_spec, resolve_arxiv_categories
from app.services.arxiv_ingestion import upsert_arxiv_paper
from app.services.arxiv_normalization import normalize_arxiv_paper
from app.services.enrichment import normalize_openalex_paper, upsert_openalex_paper
from app.services.ingestion import record_item_failure, upsert_crossref_paper
from app.services.normalization import normalize_crossref_paper
from app.tasks.celery_app import celery_app


@celery_app.task(name="source.dispatch_due")  # type: ignore[untyped-decorator]
def dispatch_due() -> dict[str, int]:
    watch_ids = asyncio.run(_claim_due_watch_ids())
    for watch_id in watch_ids:
        celery_app.send_task("source.poll", args=[watch_id])
    return {"dispatched": len(watch_ids)}


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    name="source.poll",
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=5,
)
def poll_source(self: Task, source_watch_id: int) -> dict[str, Any]:
    try:
        return asyncio.run(_poll_source(source_watch_id))
    except (ArxivRetryableError, CrossrefRetryableError, OpenAlexRetryableError) as exc:
        retries = int(self.request.retries)
        countdown = exc.retry_after or min(300.0, (2**retries) + _jitter())
        raise self.retry(exc=exc, countdown=countdown) from exc
    except Exception as exc:
        retries = int(self.request.retries)
        countdown = min(300.0, (2**retries) + _jitter())
        raise self.retry(exc=exc, countdown=countdown) from exc


def _jitter() -> float:
    return secrets.randbelow(1000) / 1000


async def _claim_due_watch_ids() -> list[int]:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            return await claim_due_watch_ids(db)
    finally:
        await engine.dispose()


async def _poll_source(source_watch_id: int) -> dict[str, Any]:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        async with engine.connect() as connection:
            locked = bool(
                await connection.scalar(
                    text("SELECT pg_try_advisory_lock(:watch_id)"),
                    {"watch_id": source_watch_id},
                )
            )
            await connection.commit()
            if not locked:
                return {"status": "locked", "watch_id": source_watch_id}
            db = AsyncSession(bind=connection, expire_on_commit=False)
            try:
                context = await get_watch_context(db, source_watch_id)
                if context is None:
                    return {"status": "inactive", "watch_id": source_watch_id}
                if context.watch.source_platform == "crossref":
                    return await _poll_crossref(
                        db=db,
                        redis=redis,
                        settings=settings,
                        context=context,
                    )
                if context.watch.source_platform == "openalex":
                    return await _poll_openalex(
                        db=db,
                        redis=redis,
                        settings=settings,
                        context=context,
                    )
                if context.watch.source_platform == "arxiv":
                    return await _poll_arxiv(
                        db=db,
                        redis=redis,
                        settings=settings,
                        context=context,
                    )
                await record_watch_error(
                    db,
                    context=context,
                    code="unsupported_source",
                    message="Source platform is not supported",
                    disable=True,
                )
                return {
                    "status": "disabled",
                    "watch_id": source_watch_id,
                    "code": "unsupported_source",
                }
            except (ArxivError, CrossrefError, OpenAlexError) as exc:
                await db.rollback()
                context = await get_watch_context(db, source_watch_id)
                if context is not None:
                    disable = isinstance(
                        exc,
                        (
                            ArxivCatalogDriftError,
                            ArxivConfigurationError,
                            ArxivProtocolError,
                            CrossrefBlockedError,
                            OpenAlexConfigurationError,
                            OpenAlexPlanError,
                            OpenAlexNotFoundError,
                            OpenAlexCapacityError,
                        ),
                    )
                    await record_watch_error(
                        db,
                        context=context,
                        code=exc.code,
                        message=str(exc),
                        disable=disable,
                        schedule_next=not exc.retryable and not disable,
                    )
                if exc.retryable:
                    raise
                return {
                    "status": "disabled" if disable else "failed",
                    "watch_id": source_watch_id,
                    "code": exc.code,
                }
            finally:
                await db.close()
                await connection.execute(
                    text("SELECT pg_advisory_unlock(:watch_id)"),
                    {"watch_id": source_watch_id},
                )
                await connection.commit()
    finally:
        await redis.aclose()
        await engine.dispose()


async def _poll_arxiv(
    *,
    db: AsyncSession,
    redis: Redis,
    settings: Settings,
    context: WatchContext,
) -> dict[str, Any]:
    prefix = "category:"
    if context.watch.watch_type != "category" or not context.watch.condition_key.startswith(prefix):
        raise ArxivConfigurationError("arXiv watch has an invalid category scope")
    category_code = context.watch.condition_key.removeprefix(prefix)
    try:
        category = resolve_arxiv_categories([category_code])[0]
        set_spec = arxiv_oai_set_spec(category)
    except (RuntimeError, ValueError) as exc:
        raise ArxivCatalogDriftError("arXiv watched category is absent or inconsistent") from exc
    processed = 0
    failed = 0
    pages = 0
    windows = 0
    async with ArxivClient(settings, redis) as client:
        while windows < settings.arxiv_max_windows_per_task:
            window = await prepare_arxiv_window(
                db,
                context=context,
                initial_lookback_days=settings.arxiv_initial_lookback_days,
                window_days=settings.arxiv_window_days,
            )
            token: str | None = None
            while True:
                page = await client.list_records_page(
                    set_spec=set_spec,
                    from_date=window.from_date,
                    until_date=window.until_date,
                    resumption_token=token,
                )
                pages += 1
                for item_failure in page.failures:
                    failed += 1
                    await record_item_failure(
                        db,
                        watch_id=context.watch.id,
                        source_record_id=item_failure.source_record_id,
                        error_code=item_failure.error_code,
                        message=item_failure.message,
                    )
                matched_paper_ids: list[int] = []
                for raw_paper in page.items:
                    try:
                        paper = normalize_arxiv_paper(
                            raw_paper, watched_category_code=category_code
                        )
                        paper_id = await upsert_arxiv_paper(db, paper=paper, settings=settings)
                    except ValueError as exc:
                        failed += 1
                        await record_item_failure(
                            db,
                            watch_id=context.watch.id,
                            source_record_id=raw_paper.source_record_id,
                            error_code="normalization_failed",
                            message=str(exc),
                        )
                        continue
                    if paper.unknown_category_codes:
                        failed += 1
                        await record_item_failure(
                            db,
                            watch_id=context.watch.id,
                            source_record_id=raw_paper.source_record_id,
                            error_code="arxiv_category_catalog_drift",
                            message="arXiv record contains an unknown cross-list category",
                        )
                    matched_paper_ids.append(paper_id)
                    processed += 1
                await db.commit()
                _dispatch_paper_matches(matched_paper_ids)
                await _dispatch_watch_subscription_matches(db, context.watch.id)
                token = page.next_cursor
                if token is None:
                    break
                if pages >= settings.arxiv_max_pages_per_task:
                    raise ArxivRetryableError("arXiv OAI window exceeded its page cap")
            await complete_arxiv_window(db, context=context, window=window)
            windows += 1
            if window.until_date >= utc_now().date():
                break
            if pages >= settings.arxiv_max_pages_per_task:
                break
    return {
        "status": "completed",
        "watch_id": context.watch.id,
        "windows": windows,
        "pages": pages,
        "processed": processed,
        "failed": failed,
    }


async def _poll_crossref(
    *,
    db: AsyncSession,
    redis: Redis,
    settings: Settings,
    context: WatchContext,
) -> dict[str, Any]:
    if context.journal is None:
        raise CrossrefError("Crossref watch is missing its Journal")
    window_end = await prepare_window(db, context.checkpoint)
    from_updated = context.checkpoint.high_water_updated_at
    if from_updated is None:
        raise RuntimeError("Crossref checkpoint has no update-time high-water")
    cursor = "*"
    processed = 0
    failed = 0
    pages = 0
    async with CrossrefClient(settings, redis) as client:
        while True:
            page = await client.get_works_page(
                issn=context.journal.canonical_issn,
                from_updated_at=from_updated,
                until_updated_at=window_end,
                cursor=cursor,
            )
            pages += 1
            for item_failure in page.failures:
                failed += 1
                await record_item_failure(
                    db,
                    watch_id=context.watch.id,
                    source_record_id=item_failure.source_record_id,
                    error_code=item_failure.error_code,
                    message=item_failure.message,
                )
            matched_paper_ids: list[int] = []
            for raw_paper in page.items:
                try:
                    paper = normalize_crossref_paper(raw_paper)
                except ValueError as exc:
                    failed += 1
                    await record_item_failure(
                        db,
                        watch_id=context.watch.id,
                        source_record_id=raw_paper.source_record_id,
                        error_code="normalization_failed",
                        message=str(exc),
                    )
                    continue
                paper_id = await upsert_crossref_paper(
                    db,
                    journal_id=context.journal.id,
                    paper=paper,
                )
                matched_paper_ids.append(paper_id)
                processed += 1
            await db.commit()
            _dispatch_paper_matches(matched_paper_ids)
            await _dispatch_watch_subscription_matches(db, context.watch.id)
            if page.item_count < settings.crossref_rows:
                break
            if not page.next_cursor:
                raise CrossrefRetryableError("Crossref full page did not provide a next cursor")
            cursor = page.next_cursor
    await complete_window(db, context=context, window_end=window_end)
    return {
        "status": "completed",
        "watch_id": context.watch.id,
        "pages": pages,
        "processed": processed,
        "failed": failed,
    }


async def _poll_openalex(
    *,
    db: AsyncSession,
    redis: Redis,
    settings: Settings,
    context: WatchContext,
) -> dict[str, Any]:
    if context.journal is None:
        raise OpenAlexError("OpenAlex watch is missing its Journal")
    window = await prepare_openalex_window(
        db,
        context=context,
        overlap_days=settings.openalex_publication_overlap_days,
        bootstrap_max_pages=settings.openalex_bootstrap_max_pages,
        incremental_max_pages=settings.openalex_incremental_max_pages,
        rescan_interval_days=settings.openalex_rescan_interval_days,
    )
    processed = 0
    failed = 0
    pages = 0
    cursor = "*"
    async with OpenAlexClient(settings, redis) as client:
        source_id = await _resolve_openalex_source(db, client=client, context=context)
        while True:
            page = await client.get_works_page(
                source_id=source_id,
                cursor=cursor,
                from_publication_date=window.from_publication_date,
                to_publication_date=window.to_publication_date,
            )
            pages += 1
            for item_failure in page.failures:
                failed += 1
                await record_item_failure(
                    db,
                    watch_id=context.watch.id,
                    source_record_id=item_failure.source_record_id,
                    error_code=item_failure.error_code,
                    message=item_failure.message,
                )
            matched_paper_ids: list[int] = []
            for raw_paper in page.items:
                try:
                    paper = normalize_openalex_paper(raw_paper)
                except ValueError as exc:
                    failed += 1
                    await record_item_failure(
                        db,
                        watch_id=context.watch.id,
                        source_record_id=raw_paper.source_record_id,
                        error_code="normalization_failed",
                        message=str(exc),
                    )
                    continue
                paper_id = await upsert_openalex_paper(
                    db,
                    journal_id=context.journal.id,
                    paper=paper,
                )
                matched_paper_ids.append(paper_id)
                processed += 1
            await db.commit()
            _dispatch_paper_matches(matched_paper_ids)
            await _dispatch_watch_subscription_matches(db, context.watch.id)
            if page.item_count < settings.openalex_rows or not page.next_cursor:
                break
            if pages >= window.max_pages:
                if window.mode == "incremental":
                    raise OpenAlexCapacityError("OpenAlex publication window exceeded its page cap")
                break
            cursor = page.next_cursor
    await complete_openalex_window(db, context=context, window=window)
    return {
        "status": "completed",
        "watch_id": context.watch.id,
        "mode": window.mode,
        "pages": pages,
        "processed": processed,
        "failed": failed,
    }


async def _resolve_openalex_source(
    db: AsyncSession,
    *,
    client: OpenAlexClient,
    context: WatchContext,
) -> str:
    if context.journal is None:
        raise OpenAlexError("OpenAlex watch is missing its Journal")
    existing = await db.scalar(
        select(JournalSourceIdentifier).where(
            JournalSourceIdentifier.journal_id == context.journal.id,
            JournalSourceIdentifier.source_platform == "openalex",
        )
    )
    if existing is not None:
        return existing.source_id
    aliases = list(
        (
            await db.scalars(
                select(JournalISSN.issn)
                .where(JournalISSN.journal_id == context.journal.id)
                .order_by(JournalISSN.issn)
            )
        ).all()
    )
    if context.journal.canonical_issn not in aliases:
        aliases.append(context.journal.canonical_issn)
    resolved: dict[str, OpenAlexSource] = {}
    for issn in aliases:
        try:
            source = await client.get_source_by_issn(issn)
        except OpenAlexNotFoundError:
            continue
        resolved[source.source_id] = source
    if not resolved:
        raise OpenAlexNotFoundError("OpenAlex Source could not be resolved for this journal")
    if len(resolved) > 1:
        raise OpenAlexError("Journal ISSN aliases resolve to conflicting OpenAlex Sources")
    source = next(iter(resolved.values()))
    await db.execute(
        insert(JournalSourceIdentifier)
        .values(
            journal_id=context.journal.id,
            source_platform="openalex",
            source_id=source.source_id,
        )
        .on_conflict_do_update(
            constraint="uq_journal_source_platform",
            set_={"source_id": source.source_id},
        )
    )
    await db.commit()
    return source.source_id


async def _dispatch_watch_subscription_matches(db: AsyncSession, source_watch_id: int) -> None:
    subscription_ids = list(
        (
            await db.scalars(
                select(SubscriptionWatch.subscription_id)
                .join(Subscription, Subscription.id == SubscriptionWatch.subscription_id)
                .where(
                    SubscriptionWatch.source_watch_id == source_watch_id,
                    Subscription.enabled.is_(True),
                    Subscription.configuration_status == "ready",
                )
                .distinct()
            )
        ).all()
    )
    for subscription_id in subscription_ids:
        celery_app.send_task("subscription.match", args=[str(subscription_id)])


def _dispatch_paper_matches(paper_ids: list[int]) -> None:
    for paper_id in sorted(set(paper_ids)):
        celery_app.send_task("paper.match", args=[paper_id])
        celery_app.send_task("paper.relate", args=[paper_id])
