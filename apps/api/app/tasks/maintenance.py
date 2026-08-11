import asyncio

from app.core.config import get_settings
from app.core.database import create_database_engine, create_session_factory
from app.repositories.watches import recover_stale_source_watches
from app.tasks.celery_app import celery_app


@celery_app.task(name="source.recover_stale")  # type: ignore[untyped-decorator]
def recover_stale() -> dict[str, int]:
    return asyncio.run(_recover_stale())


async def _recover_stale() -> dict[str, int]:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            return await recover_stale_source_watches(
                db,
                stale_after_seconds=settings.source_stale_recovery_seconds,
            )
    finally:
        await engine.dispose()
