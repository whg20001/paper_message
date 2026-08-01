import uuid
from datetime import date

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feed import DailyFeed, FeedItem
from app.models.paper import Paper
from app.models.subscription import Subscription
from app.models.subscription_match import SubscriptionMatch
from app.repositories.feeds import ensure_daily_feed
from app.security.sessions import utc_now
from app.services.dates import local_feed_date
from app.services.matching import CLASSIFIER_VERSION


async def materialize_feed(db: AsyncSession, *, daily_feed_id: int) -> int:
    feed = await db.get(DailyFeed, daily_feed_id)
    if feed is None:
        return 0
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:feed_identity, 0))"),
        {"feed_identity": f"{feed.subscription_id}:{feed.feed_date.isoformat()}"},
    )
    await db.refresh(feed)
    subscription = await db.get(Subscription, feed.subscription_id)
    if subscription is None or not subscription.enabled:
        feed.status = "failed"
        feed.last_error_code = "subscription_inactive"
        feed.last_error_message = "Subscription is not active"
        return 0
    if subscription.configuration_status != "ready":
        feed.status = "failed"
        feed.last_error_code = "subscription_needs_filters"
        feed.last_error_message = "Subscription needs field configuration"
        return 0
    feed.filter_version = subscription.filter_version
    feed.classifier_version = CLASSIFIER_VERSION
    feed.timezone = subscription.timezone
    rows = list(
        (
            await db.execute(
                select(SubscriptionMatch, Paper)
                .join(Paper, Paper.id == SubscriptionMatch.paper_id)
                .where(
                    SubscriptionMatch.subscription_id == subscription.id,
                    SubscriptionMatch.filter_version == subscription.filter_version,
                    SubscriptionMatch.classifier_version == CLASSIFIER_VERSION,
                )
                .order_by(
                    SubscriptionMatch.score.desc(),
                    Paper.published_online_date.desc().nullslast(),
                    Paper.published_print_date.desc().nullslast(),
                    Paper.published_date.desc().nullslast(),
                    Paper.issued_date.desc().nullslast(),
                    Paper.first_seen_at.desc(),
                    Paper.id.desc(),
                )
                .limit(subscription.daily_item_limit)
            )
        ).all()
    )
    await db.execute(delete(FeedItem).where(FeedItem.daily_feed_id == feed.id))
    if rows:
        await db.execute(
            insert(FeedItem),
            [
                {
                    "daily_feed_id": feed.id,
                    "paper_id": paper.id,
                    "rank": index,
                    "score": match.score,
                    "reason_snapshot": match.matched_rules,
                }
                for index, (match, paper) in enumerate(rows, start=1)
            ],
        )
    feed.status = "ready"
    feed.materialized_at = utc_now()
    feed.last_error_code = None
    feed.last_error_message = None
    return len(rows)


async def ensure_user_latest_feeds(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    subscription_id: uuid.UUID | None,
) -> list[int]:
    query = select(Subscription).where(
        Subscription.user_id == user_id,
        Subscription.enabled.is_(True),
        Subscription.configuration_status == "ready",
    )
    if subscription_id is not None:
        query = query.where(Subscription.id == subscription_id)
    subscriptions = list((await db.scalars(query.order_by(Subscription.id))).all())
    feed_ids: list[int] = []
    now = utc_now()
    for subscription in subscriptions:
        target_date = local_feed_date(now, subscription.timezone)
        feed = await ensure_daily_feed(
            db,
            subscription=subscription,
            feed_date=target_date,
            classifier_version=CLASSIFIER_VERSION,
        )
        if feed.status != "ready":
            feed_ids.append(feed.id)
    return feed_ids


async def ensure_due_feeds(db: AsyncSession) -> list[int]:
    subscriptions = list(
        (
            await db.scalars(
                select(Subscription).where(
                    Subscription.enabled.is_(True),
                    Subscription.configuration_status == "ready",
                )
            )
        ).all()
    )
    now = utc_now()
    feed_ids: list[int] = []
    for subscription in subscriptions:
        feed = await ensure_daily_feed(
            db,
            subscription=subscription,
            feed_date=local_feed_date(now, subscription.timezone),
            classifier_version=CLASSIFIER_VERSION,
        )
        if feed.status != "ready":
            feed_ids.append(feed.id)
    return feed_ids


async def historical_feed_exists(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    feed_date: date,
    subscription_id: uuid.UUID | None,
) -> bool:
    query = (
        select(DailyFeed.id)
        .join(Subscription, Subscription.id == DailyFeed.subscription_id)
        .where(Subscription.user_id == user_id, DailyFeed.feed_date == feed_date)
    )
    if subscription_id is not None:
        query = query.where(Subscription.id == subscription_id)
    return await db.scalar(query.limit(1)) is not None
