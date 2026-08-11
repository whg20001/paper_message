import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.paper import Paper, PaperKeyword
from app.models.subscription import Subscription, SubscriptionJournal
from app.models.subscription_filter import SubscriptionFilter, SubscriptionTaxonomyFilter
from app.models.subscription_match import SubscriptionMatch
from app.models.taxonomy import PaperTopic, TaxonomyNode
from app.repositories.papers import list_journal_papers
from app.repositories.taxonomy import taxonomy_ancestor_ids
from app.services.matching import (
    CLASSIFIER_VERSION,
    MatchFilterSpec,
    PaperMatchInput,
    TaxonomyMatchEvidence,
    match_paper,
)


@dataclass(frozen=True, slots=True)
class MatchView:
    paper: Paper
    score: int
    reasons: tuple[dict[str, Any], ...]


async def load_subscription_filter_spec(
    db: AsyncSession, subscription_id: uuid.UUID
) -> MatchFilterSpec:
    filters = list(
        (
            await db.scalars(
                select(SubscriptionFilter)
                .where(SubscriptionFilter.subscription_id == subscription_id)
                .order_by(SubscriptionFilter.id)
            )
        ).all()
    )
    taxonomy_ids = list(
        (
            await db.scalars(
                select(SubscriptionTaxonomyFilter.taxonomy_node_id)
                .where(SubscriptionTaxonomyFilter.subscription_id == subscription_id)
                .order_by(SubscriptionTaxonomyFilter.taxonomy_node_id)
            )
        ).all()
    )
    subscription = await db.get(Subscription, subscription_id)
    if subscription is None:
        raise ValueError("Subscription does not exist")
    return MatchFilterSpec(
        include_keywords=tuple(
            item.raw_value for item in filters if item.filter_type == "include_keyword"
        ),
        exclude_keywords=tuple(
            item.raw_value for item in filters if item.filter_type == "exclude_keyword"
        ),
        taxonomy_node_ids=tuple(taxonomy_ids),
        match_mode=subscription.match_mode,
    )


async def preview_matches(
    db: AsyncSession,
    *,
    journal_id: int,
    spec: MatchFilterSpec,
    candidate_limit: int = 500,
    result_limit: int = 20,
) -> tuple[int, list[MatchView]]:
    papers = await list_journal_papers(db, journal_id=journal_id, limit=candidate_limit)
    matches: list[MatchView] = []
    for paper in papers:
        result = match_paper(spec, await _paper_match_input(db, paper.id, paper.title))
        if result is not None:
            matches.append(MatchView(paper=paper, score=result.score, reasons=result.matched_rules))
    matches.sort(key=lambda item: -item.score)
    return len(papers), matches[:result_limit]


async def preview_taxonomy_matches(
    db: AsyncSession,
    *,
    taxonomy_node_ids: list[int],
    spec: MatchFilterSpec,
    candidate_limit: int = 500,
    result_limit: int = 20,
) -> tuple[int, list[MatchView]]:
    papers = await _list_taxonomy_papers(
        db, taxonomy_node_ids=taxonomy_node_ids, limit=candidate_limit
    )
    matches: list[MatchView] = []
    for paper in papers:
        result = match_paper(spec, await _paper_match_input(db, paper.id, paper.title))
        if result is not None:
            matches.append(MatchView(paper=paper, score=result.score, reasons=result.matched_rules))
    matches.sort(key=lambda item: (-item.score, -item.paper.id))
    return len(papers), matches[:result_limit]


async def recompute_subscription_matches(db: AsyncSession, *, subscription_id: uuid.UUID) -> int:
    subscription = await db.get(Subscription, subscription_id)
    if subscription is None or subscription.configuration_status != "ready":
        return 0
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:subscription_id, 0))"),
        {"subscription_id": str(subscription_id)},
    )
    spec = await load_subscription_filter_spec(db, subscription_id)
    if subscription.subscription_type == "preprint":
        papers = await _list_taxonomy_papers(
            db,
            taxonomy_node_ids=list(spec.taxonomy_node_ids),
            limit=500,
        )
    else:
        journal_id = await db.scalar(
            select(SubscriptionJournal.journal_id).where(
                SubscriptionJournal.subscription_id == subscription_id
            )
        )
        if journal_id is None:
            return 0
        papers = await list_journal_papers(db, journal_id=journal_id, limit=500)
    await db.execute(
        delete(SubscriptionMatch).where(
            SubscriptionMatch.subscription_id == subscription_id,
            SubscriptionMatch.filter_version == subscription.filter_version,
            SubscriptionMatch.classifier_version == CLASSIFIER_VERSION,
        )
    )
    count = 0
    for paper in papers:
        result = match_paper(spec, await _paper_match_input(db, paper.id, paper.title))
        if result is None:
            continue
        await _upsert_match(
            db,
            subscription=subscription,
            paper_id=paper.id,
            score=result.score,
            reasons=list(result.matched_rules),
        )
        count += 1
    return count


async def recompute_paper_matches(db: AsyncSession, *, paper_id: int) -> int:
    paper = await db.get(Paper, paper_id)
    if paper is None:
        return 0
    if paper.record_kind == "preprint":
        paper_taxonomy_ids = select(PaperTopic.taxonomy_node_id).where(
            PaperTopic.paper_id == paper.id,
            PaperTopic.source_platform == "arxiv",
        )
        subscriptions = list(
            (
                await db.scalars(
                    select(Subscription)
                    .join(
                        SubscriptionTaxonomyFilter,
                        SubscriptionTaxonomyFilter.subscription_id == Subscription.id,
                    )
                    .where(
                        Subscription.subscription_type == "preprint",
                        SubscriptionTaxonomyFilter.taxonomy_node_id.in_(paper_taxonomy_ids),
                        Subscription.enabled.is_(True),
                        Subscription.configuration_status == "ready",
                    )
                    .distinct()
                )
            ).all()
        )
    elif paper.journal_id is not None:
        subscriptions = list(
            (
                await db.scalars(
                    select(Subscription)
                    .join(
                        SubscriptionJournal,
                        SubscriptionJournal.subscription_id == Subscription.id,
                    )
                    .where(
                        SubscriptionJournal.journal_id == paper.journal_id,
                        Subscription.enabled.is_(True),
                        Subscription.configuration_status == "ready",
                    )
                )
            ).all()
        )
    else:
        return 0
    paper_input = await _paper_match_input(db, paper.id, paper.title)
    count = 0
    for subscription in subscriptions:
        spec = await load_subscription_filter_spec(db, subscription.id)
        result = match_paper(spec, paper_input)
        await db.execute(
            delete(SubscriptionMatch).where(
                SubscriptionMatch.subscription_id == subscription.id,
                SubscriptionMatch.paper_id == paper.id,
                SubscriptionMatch.filter_version == subscription.filter_version,
                SubscriptionMatch.classifier_version == CLASSIFIER_VERSION,
            )
        )
        if result is not None:
            await _upsert_match(
                db,
                subscription=subscription,
                paper_id=paper.id,
                score=result.score,
                reasons=list(result.matched_rules),
            )
            count += 1
    return count


async def _paper_match_input(db: AsyncSession, paper_id: int, title: str) -> PaperMatchInput:
    keywords = tuple(
        (
            await db.scalars(
                select(PaperKeyword.value)
                .where(PaperKeyword.paper_id == paper_id)
                .order_by(PaperKeyword.value)
            )
        ).all()
    )
    topic_rows = list(
        (
            await db.execute(
                select(PaperTopic.taxonomy_node_id, TaxonomyNode)
                .join(TaxonomyNode, TaxonomyNode.id == PaperTopic.taxonomy_node_id)
                .where(PaperTopic.paper_id == paper_id)
            )
        ).all()
    )
    evidence: list[TaxonomyMatchEvidence] = []
    for node_id, node in topic_rows:
        evidence.append(
            TaxonomyMatchEvidence(
                ancestor_ids=await taxonomy_ancestor_ids(db, int(node_id)),
                source_platform=node.source_platform,
                source_id=node.source_id,
                display_name=node.display_name,
            )
        )
    return PaperMatchInput(
        title=title,
        keywords=keywords,
        topic_ancestor_ids=tuple(item.ancestor_ids for item in evidence),
        taxonomy_evidence=tuple(evidence),
    )


async def _list_taxonomy_papers(
    db: AsyncSession,
    *,
    taxonomy_node_ids: list[int],
    limit: int,
) -> list[Paper]:
    if not taxonomy_node_ids:
        return []
    return list(
        (
            await db.scalars(
                select(Paper)
                .join(PaperTopic, PaperTopic.paper_id == Paper.id)
                .where(
                    PaperTopic.taxonomy_node_id.in_(taxonomy_node_ids),
                    Paper.record_kind == "preprint",
                )
                .distinct()
                .order_by(Paper.issued_date.desc().nullslast(), Paper.id.desc())
                .limit(limit)
            )
        ).all()
    )


async def _upsert_match(
    db: AsyncSession,
    *,
    subscription: Subscription,
    paper_id: int,
    score: int,
    reasons: list[dict[str, Any]],
) -> None:
    await db.execute(
        insert(SubscriptionMatch)
        .values(
            subscription_id=subscription.id,
            paper_id=paper_id,
            filter_version=subscription.filter_version,
            classifier_version=CLASSIFIER_VERSION,
            score=score,
            matched_rules=reasons,
        )
        .on_conflict_do_update(
            constraint="uq_subscription_match_version",
            set_={"score": score, "matched_rules": reasons},
        )
    )
