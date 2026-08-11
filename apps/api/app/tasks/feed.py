import asyncio
import uuid
from typing import Any

from celery import Task

from app.core.config import get_settings
from app.core.database import create_database_engine, create_session_factory
from app.services.feeds import ensure_due_feeds, materialize_feed
from app.tasks.celery_app import celery_app, dispatch_task


@celery_app.task(name="feed.materialize_due")  # type: ignore[untyped-decorator]
def materialize_due() -> dict[str, int]:
    subscription_ids = asyncio.run(_ensure_due_feeds())
    for subscription_id in subscription_ids:
        dispatch_task("subscription.match", args=[str(subscription_id)])
    return {"dispatched": len(subscription_ids)}


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    name="feed.materialize",
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=3,
)
def materialize(self: Task, daily_feed_id: int) -> dict[str, Any]:
    try:
        return asyncio.run(_materialize(daily_feed_id))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=min(60, 2 ** int(self.request.retries))) from exc


async def _ensure_due_feeds() -> list[uuid.UUID]:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            feed_ids = await ensure_due_feeds(db)
            await db.commit()
            return feed_ids
    finally:
        await engine.dispose()


async def _materialize(daily_feed_id: int) -> dict[str, Any]:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            count = await materialize_feed(db, daily_feed_id=daily_feed_id)
            await db.commit()
            return {
                "status": "completed",
                "daily_feed_id": daily_feed_id,
                "items": count,
            }
    finally:
        await engine.dispose()
