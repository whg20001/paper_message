import uuid
from dataclasses import dataclass

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import Exists

from app.models.paper import Paper, PaperAuthor, PaperKeyword, PaperSourceRecord
from app.models.source_watch import SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription
from app.schemas.paper import AuthorResponse, PaperResponse, SourceEvidenceResponse


@dataclass(slots=True)
class FeedPage:
    total: int
    papers: list[PaperResponse]


def _visibility(user_id: uuid.UUID) -> Exists:
    return exists(
        select(1)
        .select_from(Subscription)
        .join(SubscriptionWatch, SubscriptionWatch.subscription_id == Subscription.id)
        .join(SourceWatch, SourceWatch.id == SubscriptionWatch.source_watch_id)
        .where(Subscription.user_id == user_id, SourceWatch.journal_id == Paper.journal_id)
    )


async def get_visible_paper(
    db: AsyncSession,
    *,
    paper_id: int | None = None,
    doi: str | None = None,
    user_id: uuid.UUID,
) -> PaperResponse | None:
    query = select(Paper).where(_visibility(user_id))
    if paper_id is not None:
        query = query.where(Paper.id == paper_id)
    elif doi is not None:
        query = query.where(Paper.doi == doi)
    else:
        raise ValueError("Paper ID or DOI is required")
    paper = await db.scalar(query)
    return await _paper_response(db, paper) if paper is not None else None


async def get_subscription_feed(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int,
    offset: int,
) -> FeedPage | None:
    journal_id = await db.scalar(
        select(SourceWatch.journal_id)
        .join(SubscriptionWatch, SubscriptionWatch.source_watch_id == SourceWatch.id)
        .join(Subscription, Subscription.id == SubscriptionWatch.subscription_id)
        .where(Subscription.id == subscription_id, Subscription.user_id == user_id)
    )
    if journal_id is None:
        return None
    total = int(
        await db.scalar(
            select(func.count()).select_from(Paper).where(Paper.journal_id == journal_id)
        )
        or 0
    )
    papers = list(
        (
            await db.scalars(
                select(Paper)
                .where(Paper.journal_id == journal_id)
                .order_by(
                    func.coalesce(
                        Paper.published_online_date,
                        Paper.published_print_date,
                        Paper.published_date,
                        Paper.issued_date,
                        "",
                    ).desc(),
                    Paper.id.desc(),
                )
                .limit(limit)
                .offset(offset)
            )
        ).all()
    )
    return FeedPage(total=total, papers=[await _paper_response(db, paper) for paper in papers])


async def _paper_response(db: AsyncSession, paper: Paper) -> PaperResponse:
    authors = list(
        (
            await db.scalars(
                select(PaperAuthor)
                .where(PaperAuthor.paper_id == paper.id)
                .order_by(PaperAuthor.author_order)
            )
        ).all()
    )
    subjects = list(
        (
            await db.scalars(
                select(PaperKeyword.value)
                .where(PaperKeyword.paper_id == paper.id)
                .order_by(PaperKeyword.value)
            )
        ).all()
    )
    sources = list(
        (
            await db.scalars(
                select(PaperSourceRecord)
                .where(PaperSourceRecord.paper_id == paper.id)
                .order_by(PaperSourceRecord.source_platform)
            )
        ).all()
    )
    if paper.doi is None:
        raise RuntimeError("Phase 01 paper has no DOI")
    return PaperResponse(
        id=paper.id,
        doi=paper.doi,
        title=paper.title,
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
        authors=[
            AuthorResponse(
                order=author.author_order,
                display_name=author.display_name,
                orcid=author.orcid,
                affiliation=author.affiliation,
            )
            for author in authors
        ],
        subjects=subjects,
        sources=[
            SourceEvidenceResponse(
                platform=source.source_platform,
                source_record_id=source.source_record_id,
                retrieved_at=source.retrieved_at,
            )
            for source in sources
        ],
        last_verified_at=paper.last_verified_at,
    )
