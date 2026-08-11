import asyncio
from typing import Any

from celery import Task

from app.core.config import get_settings
from app.core.database import create_database_engine, create_session_factory
from app.services.relations import recompute_publication_relations
from app.tasks.celery_app import celery_app


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    name="paper.relate",
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=3,
)
def relate_paper(self: Task, paper_id: int) -> dict[str, Any]:
    try:
        return asyncio.run(_relate_paper(paper_id))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=min(60, 2 ** int(self.request.retries))) from exc


async def _relate_paper(paper_id: int) -> dict[str, Any]:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            relations = await recompute_publication_relations(db, paper_id=paper_id)
            await db.commit()
            return {"status": "completed", "paper_id": paper_id, "relations": relations}
    finally:
        await engine.dispose()
