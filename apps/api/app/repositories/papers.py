import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import Exists

from app.adapters.crossref import doi_url
from app.adapters.openalex import openalex_url
from app.models.paper import Paper, PaperAuthor, PaperKeyword, PaperSourceRecord
from app.models.subscription import Subscription, SubscriptionJournal
from app.models.taxonomy import PaperTopic, TaxonomyNode
from app.repositories.paper_identity import resolve_paper_alias
from app.repositories.taxonomy import get_taxonomy_path
from app.schemas.paper import (
    AuthorResponse,
    KeywordResponse,
    PaperResponse,
    SourceEvidenceResponse,
    TopicEvidenceResponse,
)


@dataclass(slots=True)
class FeedPage:
    total: int
    papers: list[PaperResponse]


def _visibility(user_id: uuid.UUID) -> Exists:
    return exists(
        select(1)
        .select_from(Subscription)
        .join(
            SubscriptionJournal,
            SubscriptionJournal.subscription_id == Subscription.id,
        )
        .where(
            Subscription.user_id == user_id,
            SubscriptionJournal.journal_id == Paper.journal_id,
        )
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
        canonical_id = await resolve_paper_alias(db, paper_id)
        query = query.where(Paper.id == canonical_id)
    elif doi is not None:
        query = query.where(Paper.doi == doi)
    else:
        raise ValueError("Paper ID or DOI is required")
    paper = await db.scalar(query)
    return await build_paper_response(db, paper) if paper is not None else None


async def get_subscription_feed(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int,
    offset: int,
) -> FeedPage | None:
    journal_id = await db.scalar(
        select(SubscriptionJournal.journal_id)
        .join(Subscription, Subscription.id == SubscriptionJournal.subscription_id)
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
    papers = await list_journal_papers(db, journal_id=journal_id, limit=limit, offset=offset)
    return FeedPage(total=total, papers=[await build_paper_response(db, paper) for paper in papers])


async def list_journal_papers(
    db: AsyncSession,
    *,
    journal_id: int,
    limit: int = 500,
    offset: int = 0,
) -> list[Paper]:
    return list(
        (
            await db.scalars(
                select(Paper)
                .where(Paper.journal_id == journal_id)
                .order_by(*paper_ordering())
                .limit(limit)
                .offset(offset)
            )
        ).all()
    )


def paper_ordering() -> tuple[ColumnElement[Any], ...]:
    return (
        func.coalesce(
            Paper.published_online_date,
            Paper.published_print_date,
            Paper.published_date,
            Paper.issued_date,
            "",
        ).desc(),
        Paper.first_seen_at.desc(),
        Paper.id.desc(),
    )


async def build_paper_response(db: AsyncSession, paper: Paper) -> PaperResponse:
    authors = list(
        (
            await db.scalars(
                select(PaperAuthor)
                .where(PaperAuthor.paper_id == paper.id)
                .order_by(PaperAuthor.source_platform, PaperAuthor.author_order)
            )
        ).all()
    )
    preferred_source = (
        "crossref"
        if any(author.source_platform == "crossref" for author in authors)
        else "openalex"
    )
    selected_authors = [a for a in authors if a.source_platform == preferred_source]
    keywords = list(
        (
            await db.scalars(
                select(PaperKeyword)
                .where(PaperKeyword.paper_id == paper.id)
                .order_by(PaperKeyword.source_platform, PaperKeyword.value)
            )
        ).all()
    )
    topic_rows = list(
        (
            await db.execute(
                select(PaperTopic, TaxonomyNode)
                .join(TaxonomyNode, TaxonomyNode.id == PaperTopic.taxonomy_node_id)
                .where(PaperTopic.paper_id == paper.id)
                .order_by(TaxonomyNode.display_name)
            )
        ).all()
    )
    topics: list[TopicEvidenceResponse] = []
    for paper_topic, topic_node in topic_rows:
        path = await get_taxonomy_path(db, topic_node.id)
        if path is None:
            continue
        topics.append(
            TopicEvidenceResponse(
                topic_id=topic_node.id,
                topic_name=topic_node.display_name,
                topic_source_id=topic_node.source_id,
                subfield_name=path.subfield_name,
                field_name=path.field_name,
                domain_name=path.domain_name,
                score=paper_topic.score,
                source_platform=paper_topic.source_platform,
            )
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
                source_platform=author.source_platform,
            )
            for author in selected_authors
        ],
        subjects=[
            keyword.value
            for keyword in keywords
            if keyword.source_platform == "crossref" and keyword.keyword_type == "subject"
        ],
        keywords=[
            KeywordResponse(
                value=keyword.value,
                keyword_type=keyword.keyword_type,
                source_platform=keyword.source_platform,
            )
            for keyword in keywords
        ],
        topics=topics,
        sources=[
            SourceEvidenceResponse(
                platform=source.source_platform,
                source_record_id=source.source_record_id,
                source_url=_source_url(source),
                source_created_at=source.source_created_at,
                source_updated_at=source.source_updated_at,
                retrieved_at=source.retrieved_at,
            )
            for source in sources
        ],
        last_verified_at=paper.last_verified_at,
    )


def _source_url(source: PaperSourceRecord) -> str:
    if source.source_platform == "crossref":
        return doi_url(source.source_record_id)
    if source.source_platform == "openalex":
        return openalex_url(source.source_record_id)
    raise ValueError("Unsupported paper source platform")
