from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.paper import Paper, PaperAuthor, PaperSourceRecord
from app.repositories.relations import clear_candidate_relations, upsert_publication_relation
from app.services.matching import normalize_match_text


async def recompute_publication_relations(db: AsyncSession, *, paper_id: int) -> int:
    paper = await db.get(Paper, paper_id)
    if paper is None:
        return 0
    if paper.record_kind == "preprint":
        return await _relate_preprint(db, preprint=paper)
    if paper.record_kind == "journal_article" and paper.doi:
        preprint_ids = set(
            (
                await db.scalars(
                    select(PaperSourceRecord.paper_id).where(
                        PaperSourceRecord.source_platform == "arxiv",
                        PaperSourceRecord.raw_metadata["related_doi"].astext == paper.doi,
                    )
                )
            ).all()
        )
        preprint_ids.update(
            (
                await db.scalars(
                    select(Paper.id).where(
                        Paper.record_kind == "preprint",
                        Paper.normalized_title == paper.normalized_title,
                    )
                )
            ).all()
        )
        count = 0
        for preprint_id in sorted(preprint_ids):
            count += await _relate_preprint_id(db, int(preprint_id))
        return count
    return 0


async def _relate_preprint_id(db: AsyncSession, preprint_id: int) -> int:
    preprint = await db.get(Paper, preprint_id)
    if preprint is None or preprint.record_kind != "preprint":
        return 0
    return await _relate_preprint(db, preprint=preprint)


async def _relate_preprint(db: AsyncSession, *, preprint: Paper) -> int:
    await clear_candidate_relations(db, preprint_id=preprint.id)
    count = 0
    source = await db.scalar(
        select(PaperSourceRecord).where(
            PaperSourceRecord.paper_id == preprint.id,
            PaperSourceRecord.source_platform == "arxiv",
        )
    )
    related_doi = source.raw_metadata.get("related_doi") if source is not None else None
    confirmed_target: Paper | None = None
    if isinstance(related_doi, str):
        confirmed_target = await db.scalar(
            select(Paper).where(
                Paper.doi == related_doi,
                Paper.record_kind == "journal_article",
            )
        )
        if confirmed_target is not None:
            await upsert_publication_relation(
                db,
                from_paper_id=preprint.id,
                to_paper_id=confirmed_target.id,
                status="confirmed",
                confidence=Decimal("1.00"),
                evidence={"method": "arxiv_doi", "doi": related_doi},
            )
            count += 1
    preprint_year = preprint.first_submitted_at.year if preprint.first_submitted_at else None
    if preprint_year is None:
        return count
    candidates = list(
        (
            await db.scalars(
                select(Paper)
                .where(
                    Paper.record_kind == "journal_article",
                    Paper.normalized_title == preprint.normalized_title,
                    Paper.id != (confirmed_target.id if confirmed_target else -1),
                )
                .order_by(Paper.id)
                .limit(5)
            )
        ).all()
    )
    preprint_authors = await _normalized_authors(db, paper_id=preprint.id, source="arxiv")
    for target in candidates:
        target_year = _publication_year(target)
        if target_year is None or abs(target_year - preprint_year) > 2:
            continue
        target_authors = await _preferred_journal_authors(db, paper_id=target.id)
        if not _authors_overlap(preprint_authors, target_authors):
            continue
        await upsert_publication_relation(
            db,
            from_paper_id=preprint.id,
            to_paper_id=target.id,
            status="candidate",
            confidence=Decimal("0.60"),
            evidence={
                "method": "title_author_year",
                "exact_title": True,
                "author_match": True,
                "year_delta": abs(target_year - preprint_year),
            },
        )
        count += 1
    return count


async def _normalized_authors(db: AsyncSession, *, paper_id: int, source: str) -> tuple[str, ...]:
    names = list(
        (
            await db.scalars(
                select(PaperAuthor.display_name).where(
                    PaperAuthor.paper_id == paper_id,
                    PaperAuthor.source_platform == source,
                )
            )
        ).all()
    )
    return tuple(normalize_match_text(name) for name in names if len(name.strip()) >= 3)


async def _preferred_journal_authors(db: AsyncSession, *, paper_id: int) -> tuple[str, ...]:
    for source in ("crossref", "openalex"):
        authors = await _normalized_authors(db, paper_id=paper_id, source=source)
        if authors:
            return authors
    return ()


def _authors_overlap(preprint: tuple[str, ...], target: tuple[str, ...]) -> bool:
    return any(
        len(target_name) >= 5 and (target_name == preprint_name or target_name in preprint_name)
        for target_name in target
        for preprint_name in preprint
    )


def _publication_year(paper: Paper) -> int | None:
    for value in (
        paper.published_online_date,
        paper.published_print_date,
        paper.published_date,
        paper.issued_date,
    ):
        if value and len(value) >= 4 and value[:4].isdigit():
            return int(value[:4])
    return None
