from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.paper import Paper, PaperAuthor, PaperKeyword, PaperSourceRecord
from app.models.paper_identity import PaperIdentifier
from app.models.task_failure import TaskFailure
from app.security.sessions import utc_now
from app.services.normalization import NormalizedPaper


async def upsert_crossref_paper(
    db: AsyncSession,
    *,
    journal_id: int,
    paper: NormalizedPaper,
) -> int:
    now = utc_now()
    paper_id = await db.scalar(
        insert(Paper)
        .values(
            doi=paper.doi,
            title=paper.title,
            normalized_title=paper.normalized_title,
            journal_id=journal_id,
            container_title=paper.container_title,
            work_type=paper.work_type,
            issued_date=paper.issued_date,
            published_date=paper.published_date,
            published_online_date=paper.published_online_date,
            published_print_date=paper.published_print_date,
            volume=paper.volume,
            issue=paper.issue,
            pages=paper.pages,
            article_number=paper.article_number,
            official_url=paper.official_url,
            record_kind="journal_article" if paper.work_type == "journal-article" else "unknown",
            first_seen_at=now,
            last_verified_at=now,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=[Paper.doi],
            set_={
                "title": paper.title,
                "normalized_title": paper.normalized_title,
                "journal_id": journal_id,
                "container_title": paper.container_title,
                "work_type": paper.work_type,
                "issued_date": paper.issued_date,
                "published_date": paper.published_date,
                "published_online_date": paper.published_online_date,
                "published_print_date": paper.published_print_date,
                "volume": paper.volume,
                "issue": paper.issue,
                "pages": paper.pages,
                "article_number": paper.article_number,
                "official_url": paper.official_url,
                "record_kind": (
                    "journal_article" if paper.work_type == "journal-article" else Paper.record_kind
                ),
                "last_verified_at": now,
                "updated_at": now,
            },
        )
        .returning(Paper.id)
    )
    if paper_id is None:
        raise RuntimeError("Paper upsert did not return an identifier")
    await db.execute(
        insert(PaperSourceRecord)
        .values(
            paper_id=paper_id,
            source_platform="crossref",
            source_record_id=paper.doi,
            source_status="active",
            raw_metadata=paper.raw_metadata,
            source_created_at=paper.source_created_at,
            source_deposited_at=paper.source_deposited_at,
            source_indexed_at=paper.source_indexed_at,
            retrieved_at=now,
        )
        .on_conflict_do_update(
            constraint="uq_paper_source_record_identity",
            set_={
                "paper_id": paper_id,
                "source_status": "active",
                "raw_metadata": paper.raw_metadata,
                "source_created_at": paper.source_created_at,
                "source_deposited_at": paper.source_deposited_at,
                "source_indexed_at": paper.source_indexed_at,
                "retrieved_at": now,
            },
        )
    )
    await db.execute(
        insert(PaperIdentifier)
        .values(
            paper_id=paper_id,
            scheme="doi",
            normalized_value=paper.doi,
            source_platform="crossref",
        )
        .on_conflict_do_update(
            constraint="uq_paper_identifier_identity",
            set_={"paper_id": paper_id, "source_platform": "crossref"},
        )
    )
    await db.execute(
        delete(PaperAuthor).where(
            PaperAuthor.paper_id == paper_id,
            PaperAuthor.source_platform == "crossref",
        )
    )
    if paper.authors:
        await db.execute(
            insert(PaperAuthor),
            [
                {
                    "paper_id": paper_id,
                    "author_order": author.order,
                    "source_platform": "crossref",
                    "given_name": author.given_name,
                    "family_name": author.family_name,
                    "display_name": author.display_name,
                    "orcid": author.orcid,
                    "affiliation": author.affiliation,
                }
                for author in paper.authors
            ],
        )
    await db.execute(
        delete(PaperKeyword).where(
            PaperKeyword.paper_id == paper_id,
            PaperKeyword.source_platform == "crossref",
        )
    )
    if paper.subjects:
        await db.execute(
            insert(PaperKeyword),
            [
                {
                    "paper_id": paper_id,
                    "value": subject,
                    "normalized_value": subject.casefold(),
                    "keyword_type": "subject",
                    "source_platform": "crossref",
                }
                for subject in paper.subjects
            ],
        )
    return paper_id


async def record_item_failure(
    db: AsyncSession,
    *,
    watch_id: int,
    source_record_id: str | None,
    error_code: str,
    message: str,
) -> None:
    db.add(
        TaskFailure(
            source_watch_id=watch_id,
            source_record_id=source_record_id,
            error_code=error_code[:64],
            retryable=False,
            attempt_count=1,
            message=message[:255],
        )
    )
