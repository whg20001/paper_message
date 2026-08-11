import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import cast

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feed import DailyFeed, FeedItem
from app.models.paper import Paper
from app.models.paper_version import PaperVersion
from app.models.subscription import Subscription
from app.schemas.feed import FeedSubscriptionMatchResponse


@dataclass(slots=True)
class AggregateFeedPaper:
    paper: Paper
    selected_revision: PaperVersion | None = None
    matches: list[FeedSubscriptionMatchResponse] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class AggregateFeedView:
    status: str
    feed_dates: tuple[date, ...]
    papers: tuple[AggregateFeedPaper, ...]


async def ensure_daily_feed(
    db: AsyncSession,
    *,
    subscription: Subscription,
    feed_date: date,
    classifier_version: str,
) -> DailyFeed:
    feed_id = await db.scalar(
        insert(DailyFeed)
        .values(
            subscription_id=subscription.id,
            feed_date=feed_date,
            timezone=subscription.timezone,
            filter_version=subscription.filter_version,
            classifier_version=classifier_version,
            status="building",
        )
        .on_conflict_do_nothing(constraint="uq_daily_feed_date")
        .returning(DailyFeed.id)
    )
    if feed_id is not None:
        feed = cast(DailyFeed | None, await db.get(DailyFeed, int(feed_id)))
        if feed is None:
            raise RuntimeError("Created feed could not be loaded")
        return feed
    feed = cast(
        DailyFeed | None,
        await db.scalar(
            select(DailyFeed).where(
                DailyFeed.subscription_id == subscription.id,
                DailyFeed.feed_date == feed_date,
            )
        ),
    )
    if feed is None:
        raise RuntimeError("Feed identity disappeared")
    if (
        feed.filter_version != subscription.filter_version
        or feed.classifier_version != classifier_version
    ):
        feed.filter_version = subscription.filter_version
        feed.classifier_version = classifier_version
        feed.timezone = subscription.timezone
        feed.status = "building"
        feed.materialized_at = None
        feed.last_error_code = None
        feed.last_error_message = None
    return feed


async def get_aggregate_feed(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    feed_date: date | None,
    subscription_id: uuid.UUID | None,
) -> AggregateFeedView | None:
    query = (
        select(DailyFeed, Subscription)
        .join(Subscription, Subscription.id == DailyFeed.subscription_id)
        .where(Subscription.user_id == user_id)
        .order_by(DailyFeed.feed_date, Subscription.name)
    )
    if feed_date is not None:
        query = query.where(DailyFeed.feed_date == feed_date)
    if subscription_id is not None:
        query = query.where(Subscription.id == subscription_id)
    rows: list[tuple[DailyFeed, Subscription]] = [
        (feed, subscription) for feed, subscription in (await db.execute(query)).all()
    ]
    if feed_date is None and rows:
        latest_by_subscription: dict[uuid.UUID, date] = {}
        for feed, subscription in rows:
            current = latest_by_subscription.get(subscription.id)
            if current is None or feed.feed_date > current:
                latest_by_subscription[subscription.id] = feed.feed_date
        rows = [
            (feed, subscription)
            for feed, subscription in rows
            if feed.feed_date == latest_by_subscription[subscription.id]
        ]
    if not rows:
        return None
    statuses = {feed.status for feed, _ in rows}
    if statuses == {"ready"}:
        aggregate_status = "ready"
    elif "ready" in statuses:
        aggregate_status = "partial"
    elif statuses == {"failed"}:
        aggregate_status = "failed"
    else:
        aggregate_status = "building"

    feeds_by_id = {feed.id: (feed, subscription) for feed, subscription in rows}
    item_rows = list(
        (
            await db.execute(
                select(FeedItem, Paper)
                .join(Paper, Paper.id == FeedItem.paper_id)
                .where(FeedItem.daily_feed_id.in_(feeds_by_id))
                .order_by(
                    FeedItem.score.desc(),
                    Paper.published_online_date.desc().nullslast(),
                    Paper.published_print_date.desc().nullslast(),
                    Paper.published_date.desc().nullslast(),
                    Paper.issued_date.desc().nullslast(),
                    Paper.first_seen_at.desc(),
                    Paper.id.desc(),
                )
            )
        ).all()
    )
    aggregated: dict[int, AggregateFeedPaper] = {}
    for item, paper in item_rows:
        _, subscription = feeds_by_id[item.daily_feed_id]
        entry = aggregated.setdefault(paper.id, AggregateFeedPaper(paper=paper))
        selected_revision = (
            await db.get(PaperVersion, item.paper_version_id)
            if item.paper_version_id is not None
            else None
        )
        if selected_revision is not None and (
            entry.selected_revision is None
            or selected_revision.version_number > entry.selected_revision.version_number
        ):
            entry.selected_revision = selected_revision
        entry.matches.append(
            FeedSubscriptionMatchResponse(
                subscription_id=subscription.id,
                subscription_name=subscription.name,
                score=item.score,
                reasons=item.reason_snapshot,
            )
        )
    papers = list(aggregated.values())
    papers.sort(
        key=lambda entry: max((match.score for match in entry.matches), default=0),
        reverse=True,
    )
    return AggregateFeedView(
        status=aggregate_status,
        feed_dates=tuple(sorted({feed.feed_date for feed, _ in rows})),
        papers=tuple(papers),
    )
