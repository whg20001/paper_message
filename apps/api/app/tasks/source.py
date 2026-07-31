import asyncio
import secrets
from typing import Any

from celery import Task
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.crossref import (
    CrossrefBlockedError,
    CrossrefClient,
    CrossrefError,
    CrossrefRetryableError,
)
from app.core.config import get_settings
from app.core.database import create_database_engine, create_session_factory
from app.repositories.watches import (
    claim_due_watch_ids,
    complete_window,
    get_watch_context,
    prepare_window,
    record_watch_error,
)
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
    except CrossrefRetryableError as exc:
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
    processed = 0
    failed = 0
    pages = 0
    try:
        async with engine.connect() as connection:
            locked = bool(
                await connection.scalar(
                    text("SELECT pg_try_advisory_lock(:watch_id)"),
                    {"watch_id": source_watch_id},
                )
            )
            # The session-level advisory lock survives commit. End the implicit
            # connection transaction so AsyncSession commits own durable work.
            await connection.commit()
            if not locked:
                return {"status": "locked", "watch_id": source_watch_id}
            db = AsyncSession(bind=connection, expire_on_commit=False)
            try:
                context = await get_watch_context(db, source_watch_id)
                if context is None:
                    return {"status": "inactive", "watch_id": source_watch_id}
                window_end = await prepare_window(db, context.checkpoint)
                cursor = "*"
                async with CrossrefClient(settings, redis) as client:
                    while True:
                        page = await client.get_works_page(
                            issn=context.journal.canonical_issn,
                            from_updated_at=context.checkpoint.high_water_updated_at,
                            until_updated_at=window_end,
                            cursor=cursor,
                        )
                        pages += 1
                        for item_failure in page.failures:
                            failed += 1
                            await record_item_failure(
                                db,
                                watch_id=source_watch_id,
                                source_record_id=item_failure.source_record_id,
                                error_code=item_failure.error_code,
                                message=item_failure.message,
                            )
                        for raw_paper in page.items:
                            try:
                                paper = normalize_crossref_paper(raw_paper)
                            except ValueError as exc:
                                failed += 1
                                await record_item_failure(
                                    db,
                                    watch_id=source_watch_id,
                                    source_record_id=raw_paper.source_record_id,
                                    error_code="normalization_failed",
                                    message=str(exc),
                                )
                                continue
                            await upsert_crossref_paper(
                                db,
                                journal_id=context.journal.id,
                                paper=paper,
                            )
                            processed += 1
                        await db.commit()
                        if page.item_count < settings.crossref_rows:
                            break
                        if not page.next_cursor:
                            raise CrossrefRetryableError(
                                "Crossref full page did not provide a next cursor"
                            )
                        cursor = page.next_cursor
                await complete_window(db, context=context, window_end=window_end)
                return {
                    "status": "completed",
                    "watch_id": source_watch_id,
                    "pages": pages,
                    "processed": processed,
                    "failed": failed,
                }
            except CrossrefError as exc:
                await db.rollback()
                context = await get_watch_context(db, source_watch_id)
                if context is not None:
                    await record_watch_error(
                        db,
                        context=context,
                        code=exc.code,
                        message=str(exc),
                        disable=isinstance(exc, CrossrefBlockedError),
                        schedule_next=not exc.retryable,
                    )
                if exc.retryable:
                    raise
                return {
                    "status": "disabled" if isinstance(exc, CrossrefBlockedError) else "failed",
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
