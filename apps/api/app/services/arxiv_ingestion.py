from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.arxiv import arxiv_abs_url
from app.core.config import Settings
from app.models.paper import Paper, PaperAuthor, PaperSourceRecord
from app.models.paper_identity import PaperIdentifier
from app.models.taxonomy import PaperTopic
from app.repositories.paper_identity import add_paper_identifier, resolve_paper_identity
from app.repositories.taxonomy import upsert_arxiv_category_path
from app.repositories.versions import upsert_arxiv_revisions
from app.security.sessions import utc_now
from app.services.arxiv_catalog import resolve_arxiv_categories
from app.services.arxiv_normalization import NormalizedArxivPaper


async def upsert_arxiv_paper(
    db: AsyncSession,
    *,
    paper: NormalizedArxivPaper,
    settings: Settings,
) -> int:
    if paper.source_status == "deleted":
        return await _mark_deleted(db, paper=paper)
    if paper.title is None or paper.normalized_title is None or not paper.revisions:
        raise ValueError("Active arXiv record is incomplete")
    resolution = await resolve_paper_identity(
        db,
        source_platform="arxiv",
        source_record_id=paper.arxiv_id,
        doi=None,
    )
    now = utc_now()
    model = await db.get(Paper, resolution.paper_id) if resolution.paper_id else None
    if model is None:
        model = Paper(
            doi=None,
            title=paper.title,
            normalized_title=paper.normalized_title,
            journal_id=None,
            container_title=None,
            work_type="preprint",
            issued_date=paper.first_submitted_at.date().isoformat()
            if paper.first_submitted_at
            else None,
            published_date=None,
            published_online_date=None,
            published_print_date=None,
            volume=None,
            issue=None,
            pages=None,
            article_number=None,
            official_url=arxiv_abs_url(paper.arxiv_id, base_url=settings.arxiv_abs_base_url),
            record_kind="preprint",
            first_submitted_at=paper.first_submitted_at,
            latest_revision_at=paper.latest_revision_at,
            first_seen_at=now,
            last_verified_at=now,
            updated_at=now,
        )
        db.add(model)
        await db.flush()
    elif model.record_kind != "preprint" or model.doi is not None:
        raise ValueError("arXiv identifier resolves to a non-preprint Paper")
    else:
        model.title = paper.title
        model.normalized_title = paper.normalized_title
        model.work_type = "preprint"
        model.issued_date = (
            paper.first_submitted_at.date().isoformat() if paper.first_submitted_at else None
        )
        model.official_url = arxiv_abs_url(paper.arxiv_id, base_url=settings.arxiv_abs_base_url)
        model.first_submitted_at = paper.first_submitted_at
        model.latest_revision_at = paper.latest_revision_at
        model.last_verified_at = now
        model.updated_at = now
        await db.flush()
    await add_paper_identifier(
        db,
        paper_id=model.id,
        scheme="arxiv",
        normalized_value=paper.arxiv_id,
        source_platform="arxiv",
    )
    await db.execute(
        insert(PaperSourceRecord)
        .values(
            paper_id=model.id,
            source_platform="arxiv",
            source_record_id=paper.arxiv_id,
            source_status="active",
            raw_metadata=paper.raw_metadata,
            source_created_at=paper.first_submitted_at,
            source_updated_at=paper.source_updated_at,
            retrieved_at=now,
        )
        .on_conflict_do_update(
            constraint="uq_paper_source_record_identity",
            set_={
                "paper_id": model.id,
                "source_status": "active",
                "raw_metadata": paper.raw_metadata,
                "source_created_at": paper.first_submitted_at,
                "source_updated_at": paper.source_updated_at,
                "retrieved_at": now,
            },
        )
    )
    await _replace_authors(db, paper_id=model.id, authors=paper.authors)
    await _replace_categories(db, paper_id=model.id, category_codes=paper.category_codes)
    await upsert_arxiv_revisions(db, paper_id=model.id, revisions=paper.revisions)
    return model.id


async def _mark_deleted(db: AsyncSession, *, paper: NormalizedArxivPaper) -> int:
    paper_id = await db.scalar(
        select(PaperIdentifier.paper_id).where(
            PaperIdentifier.scheme == "arxiv",
            PaperIdentifier.normalized_value == paper.arxiv_id,
        )
    )
    if paper_id is None:
        raise ValueError("arXiv tombstone has no existing Paper")
    now = utc_now()
    source = await db.scalar(
        select(PaperSourceRecord).where(
            PaperSourceRecord.source_platform == "arxiv",
            PaperSourceRecord.source_record_id == paper.arxiv_id,
        )
    )
    if source is None:
        raise ValueError("arXiv tombstone has no existing source record")
    source.source_status = "deleted"
    source.raw_metadata = paper.raw_metadata
    source.source_updated_at = paper.source_updated_at
    source.retrieved_at = now
    model = await db.get(Paper, int(paper_id))
    if model is not None:
        model.last_verified_at = now
    return int(paper_id)


async def _replace_authors(db: AsyncSession, *, paper_id: int, authors: tuple[str, ...]) -> None:
    await db.execute(
        delete(PaperAuthor).where(
            PaperAuthor.paper_id == paper_id,
            PaperAuthor.source_platform == "arxiv",
        )
    )
    if authors:
        await db.execute(
            insert(PaperAuthor),
            [
                {
                    "paper_id": paper_id,
                    "author_order": index,
                    "source_platform": "arxiv",
                    "given_name": None,
                    "family_name": None,
                    "display_name": author,
                    "orcid": None,
                    "affiliation": None,
                }
                for index, author in enumerate(authors)
            ],
        )


async def _replace_categories(
    db: AsyncSession, *, paper_id: int, category_codes: tuple[str, ...]
) -> None:
    await db.execute(
        delete(PaperTopic).where(
            PaperTopic.paper_id == paper_id,
            PaperTopic.source_platform == "arxiv",
        )
    )
    for category in resolve_arxiv_categories(category_codes):
        path = await upsert_arxiv_category_path(db, category=category)
        db.add(
            PaperTopic(
                paper_id=paper_id,
                taxonomy_node_id=path.category_id,
                source_platform="arxiv",
                score=None,
            )
        )
