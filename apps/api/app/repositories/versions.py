from typing import cast

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.paper_version import PaperVersion
from app.security.sessions import utc_now
from app.services.arxiv_normalization import NormalizedArxivRevision


async def upsert_arxiv_revisions(
    db: AsyncSession,
    *,
    paper_id: int,
    revisions: tuple[NormalizedArxivRevision, ...],
) -> None:
    retrieved_at = utc_now()
    for revision in revisions:
        await db.execute(
            insert(PaperVersion)
            .values(
                paper_id=paper_id,
                source_platform="arxiv",
                version_number=revision.version_number,
                version_label=revision.version_label,
                submitted_at=revision.submitted_at,
                retrieved_at=retrieved_at,
            )
            .on_conflict_do_update(
                constraint="uq_paper_version_number",
                set_={
                    "version_label": revision.version_label,
                    "submitted_at": revision.submitted_at,
                    "retrieved_at": retrieved_at,
                },
            )
        )


async def get_current_arxiv_revision(db: AsyncSession, *, paper_id: int) -> PaperVersion | None:
    return cast(
        PaperVersion | None,
        await db.scalar(
            select(PaperVersion)
            .where(PaperVersion.paper_id == paper_id, PaperVersion.source_platform == "arxiv")
            .order_by(PaperVersion.version_number.desc())
            .limit(1)
        ),
    )


async def get_arxiv_revision(db: AsyncSession, *, version_id: int | None) -> PaperVersion | None:
    if version_id is None:
        return None
    return cast(PaperVersion | None, await db.get(PaperVersion, version_id))
