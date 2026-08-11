import asyncio
import uuid
from typing import Any

from celery import Task

from app.core.config import get_settings
from app.core.database import create_database_engine, create_session_factory
from app.repositories.matches import recompute_paper_matches
from app.services.feeds import refresh_subscription_feed
from app.tasks.celery_app import celery_app


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    name="subscription.match",
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=3,
)
def match_subscription(self: Task, subscription_id: str) -> dict[str, Any]:
    try:
        parsed = uuid.UUID(subscription_id)
    except ValueError:
        return {"status": "invalid", "subscription_id": subscription_id}
    try:
        return asyncio.run(_match_subscription(parsed))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=min(60, 2 ** int(self.request.retries))) from exc


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    name="paper.match",
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=3,
)
def match_paper_task(self: Task, paper_id: int) -> dict[str, Any]:
    try:
        return asyncio.run(_match_paper(paper_id))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=min(60, 2 ** int(self.request.retries))) from exc


async def _match_subscription(subscription_id: uuid.UUID) -> dict[str, Any]:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            refresh = await refresh_subscription_feed(db, subscription_id=subscription_id)
            await db.commit()
            return {
                "status": "completed",
                "subscription_id": str(subscription_id),
                "matched": refresh.matched,
                "daily_feed_id": refresh.feed_id,
                "feed_items": refresh.items,
            }
    finally:
        await engine.dispose()


async def _match_paper(paper_id: int) -> dict[str, Any]:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            matched = await recompute_paper_matches(db, paper_id=paper_id)
            await db.commit()
            return {"status": "completed", "paper_id": paper_id, "matched": matched}
    finally:
        await engine.dispose()
