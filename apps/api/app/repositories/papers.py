import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement

from app.adapters.crossref import doi_url
from app.adapters.openalex import openalex_url
from app.models.paper import Paper, PaperAuthor, PaperKeyword, PaperSourceRecord
from app.models.paper_identity import PaperIdentifier
from app.models.paper_relation import PaperRelation
from app.models.paper_version import PaperVersion
from app.models.subscription import Subscription, SubscriptionJournal
from app.models.subscription_match import SubscriptionMatch
from app.models.taxonomy import PaperTopic, TaxonomyNode
from app.repositories.paper_identity import resolve_paper_alias
from app.repositories.taxonomy import get_arxiv_category_path, get_taxonomy_path
from app.schemas.paper import (
    ArxivCategoryEvidenceResponse,
    AuthorResponse,
    KeywordResponse,
    PaperRelationEvidenceResponse,
    PaperRelationResponse,
    PaperResponse,
    PaperRevisionResponse,
    RelatedPaperSummaryResponse,
    SourceEvidenceResponse,
    TopicEvidenceResponse,
)
from app.services.matching import CLASSIFIER_VERSION


@dataclass(slots=True)
class FeedPage:
    total: int
    papers: list[PaperResponse]


def _direct_visibility(user_id: uuid.UUID, paper_model: Any) -> ColumnElement[bool]:
    journal_access = exists(
        select(1)
        .select_from(Subscription)
        .join(
            SubscriptionJournal,
            SubscriptionJournal.subscription_id == Subscription.id,
        )
        .where(
            Subscription.user_id == user_id,
            SubscriptionJournal.journal_id == paper_model.journal_id,
        )
    )
    matched_preprint = exists(
        select(1)
        .select_from(SubscriptionMatch)
        .join(Subscription, Subscription.id == SubscriptionMatch.subscription_id)
        .where(
            Subscription.user_id == user_id,
            Subscription.subscription_type == "preprint",
            SubscriptionMatch.paper_id == paper_model.id,
            SubscriptionMatch.filter_version == Subscription.filter_version,
        )
    )
    return or_(journal_access, matched_preprint)


def _visibility(user_id: uuid.UUID) -> ColumnElement[bool]:
    visible_paper = aliased(Paper)
    directly_visible_ids = select(visible_paper.id).where(
        _direct_visibility(user_id, visible_paper)
    )
    related_access = exists(
        select(1).where(
            or_(
                (PaperRelation.from_paper_id == Paper.id)
                & (PaperRelation.to_paper_id.in_(directly_visible_ids)),
                (PaperRelation.to_paper_id == Paper.id)
                & (PaperRelation.from_paper_id.in_(directly_visible_ids)),
            )
        )
    )
    return or_(_direct_visibility(user_id, Paper), related_access)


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
    subscription = await db.scalar(
        select(Subscription).where(
            Subscription.id == subscription_id,
            Subscription.user_id == user_id,
        )
    )
    if subscription is None:
        return None
    if subscription.subscription_type == "preprint":
        match_filter = (
            SubscriptionMatch.subscription_id == subscription.id,
            SubscriptionMatch.filter_version == subscription.filter_version,
            SubscriptionMatch.classifier_version == CLASSIFIER_VERSION,
        )
        total = int(
            await db.scalar(
                select(func.count()).select_from(SubscriptionMatch).where(*match_filter)
            )
            or 0
        )
        papers = list(
            (
                await db.scalars(
                    select(Paper)
                    .join(SubscriptionMatch, SubscriptionMatch.paper_id == Paper.id)
                    .where(*match_filter)
                    .order_by(*paper_ordering())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
    else:
        journal_id = await db.scalar(
            select(SubscriptionJournal.journal_id).where(
                SubscriptionJournal.subscription_id == subscription_id
            )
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
    preferred_source = next(
        (
            source
            for source in ("crossref", "openalex", "arxiv")
            if any(author.source_platform == source for author in authors)
        ),
        "arxiv",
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
    categories: list[ArxivCategoryEvidenceResponse] = []
    for paper_topic, topic_node in topic_rows:
        if topic_node.source_platform == "arxiv":
            category_path = await get_arxiv_category_path(db, topic_node.id)
            if category_path is not None:
                categories.append(
                    ArxivCategoryEvidenceResponse(
                        taxonomy_node_id=topic_node.id,
                        code=category_path.category_code,
                        display_name=category_path.category_name,
                        group_name=category_path.group_name,
                        archive_code=category_path.archive_code,
                        path_label=category_path.path_label,
                    )
                )
            continue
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
    arxiv_id = await db.scalar(
        select(PaperIdentifier.normalized_value).where(
            PaperIdentifier.paper_id == paper.id,
            PaperIdentifier.scheme == "arxiv",
        )
    )
    current_revision = await db.scalar(
        select(PaperVersion)
        .where(PaperVersion.paper_id == paper.id, PaperVersion.source_platform == "arxiv")
        .order_by(PaperVersion.version_number.desc())
        .limit(1)
    )
    relations = await _relation_responses(db, paper=paper)
    return PaperResponse(
        id=paper.id,
        record_kind=paper.record_kind,
        doi=paper.doi,
        arxiv_id=arxiv_id,
        current_revision=_revision_response(current_revision),
        first_submitted_at=paper.first_submitted_at,
        latest_revision_at=paper.latest_revision_at,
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
        categories=categories,
        relations=relations,
        sources=[
            SourceEvidenceResponse(
                platform=source.source_platform,
                source_record_id=source.source_record_id,
                source_url=_source_url(source),
                source_status=source.source_status,
                source_created_at=source.source_created_at,
                source_updated_at=source.source_updated_at,
                retrieved_at=source.retrieved_at,
            )
            for source in sources
        ],
        last_verified_at=paper.last_verified_at,
    )


def _revision_response(version: PaperVersion | None) -> PaperRevisionResponse | None:
    if version is None:
        return None
    return PaperRevisionResponse(
        id=version.id,
        version_number=version.version_number,
        version_label=version.version_label,
        submitted_at=version.submitted_at,
    )


async def _relation_responses(db: AsyncSession, *, paper: Paper) -> list[PaperRelationResponse]:
    rows = list(
        (
            await db.scalars(
                select(PaperRelation)
                .where(
                    or_(
                        PaperRelation.from_paper_id == paper.id,
                        PaperRelation.to_paper_id == paper.id,
                    )
                )
                .order_by(PaperRelation.status, PaperRelation.id)
            )
        ).all()
    )
    result: list[PaperRelationResponse] = []
    for relation in rows:
        outbound = relation.from_paper_id == paper.id
        related_id = relation.to_paper_id if outbound else relation.from_paper_id
        related = await db.get(Paper, related_id)
        if related is None:
            continue
        related_arxiv_id = await db.scalar(
            select(PaperIdentifier.normalized_value).where(
                PaperIdentifier.paper_id == related.id,
                PaperIdentifier.scheme == "arxiv",
            )
        )
        evidence = relation.evidence
        result.append(
            PaperRelationResponse(
                direction="outbound" if outbound else "inbound",
                relation_type=relation.relation_type,
                status=relation.status,
                confidence=float(relation.confidence),
                evidence=PaperRelationEvidenceResponse(
                    method=str(evidence.get("method", "unknown")),
                    doi=evidence.get("doi") if isinstance(evidence.get("doi"), str) else None,
                    exact_title=(
                        evidence.get("exact_title")
                        if isinstance(evidence.get("exact_title"), bool)
                        else None
                    ),
                    author_match=(
                        evidence.get("author_match")
                        if isinstance(evidence.get("author_match"), bool)
                        else None
                    ),
                    year_delta=(
                        evidence.get("year_delta")
                        if isinstance(evidence.get("year_delta"), int)
                        else None
                    ),
                ),
                related_paper=RelatedPaperSummaryResponse(
                    id=related.id,
                    title=related.title,
                    record_kind=related.record_kind,
                    doi=related.doi,
                    arxiv_id=related_arxiv_id,
                    official_url=related.official_url,
                ),
            )
        )
    return result


def _source_url(source: PaperSourceRecord) -> str:
    if source.source_platform == "crossref":
        return doi_url(source.source_record_id)
    if source.source_platform == "openalex":
        return openalex_url(source.source_record_id)
    if source.source_platform == "arxiv":
        return f"https://arxiv.org/abs/{source.source_record_id}"
    raise ValueError("Unsupported paper source platform")
