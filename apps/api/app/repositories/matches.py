import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.paper import Paper, PaperKeyword
from app.models.subscription import Subscription, SubscriptionJournal
from app.models.subscription_filter import SubscriptionFilter, SubscriptionTaxonomyFilter
from app.models.subscription_match import SubscriptionMatch
from app.models.taxonomy import PaperTopic
from app.repositories.papers import list_journal_papers
from app.repositories.taxonomy import taxonomy_ancestor_ids
from app.services.matching import (
    CLASSIFIER_VERSION,
    MatchFilterSpec,
    PaperMatchInput,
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
    return MatchFilterSpec(
        include_keywords=tuple(
            item.raw_value for item in filters if item.filter_type == "include_keyword"
        ),
        exclude_keywords=tuple(
            item.raw_value for item in filters if item.filter_type == "exclude_keyword"
        ),
        taxonomy_node_ids=tuple(taxonomy_ids),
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


async def recompute_subscription_matches(db: AsyncSession, *, subscription_id: uuid.UUID) -> int:
    subscription = await db.get(Subscription, subscription_id)
    if subscription is None or subscription.configuration_status != "ready":
        return 0
    journal_id = await db.scalar(
        select(SubscriptionJournal.journal_id).where(
            SubscriptionJournal.subscription_id == subscription_id
        )
    )
    if journal_id is None:
        return 0
    spec = await load_subscription_filter_spec(db, subscription_id)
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
    if paper is None or paper.journal_id is None:
        return 0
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
    topic_ids = list(
        (
            await db.scalars(
                select(PaperTopic.taxonomy_node_id).where(PaperTopic.paper_id == paper_id)
            )
        ).all()
    )
    ancestor_paths = tuple([await taxonomy_ancestor_ids(db, node_id) for node_id in topic_ids])
    return PaperMatchInput(
        title=title,
        keywords=keywords,
        topic_ancestor_ids=ancestor_paths,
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
