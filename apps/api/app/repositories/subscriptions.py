import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.journal import Journal, JournalISSN
from app.models.source_watch import SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription, SubscriptionJournal, SubscriptionSource


@dataclass(slots=True)
class SubscriptionView:
    id: uuid.UUID
    name: str
    enabled: bool
    source_platform: str
    journal_id: int
    journal_name: str
    canonical_issn: str
    issns: list[str]
    source_watch_id: int
    created_at: datetime
    updated_at: datetime


async def list_subscriptions(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> list[SubscriptionView]:
    subscriptions = list(
        (
            await db.scalars(
                select(Subscription)
                .where(Subscription.user_id == user_id)
                .order_by(Subscription.created_at)
            )
        ).all()
    )
    return [await _view(db, subscription) for subscription in subscriptions]


async def get_subscription(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    user_id: uuid.UUID,
) -> SubscriptionView | None:
    subscription = await get_owned_subscription_model(
        db,
        subscription_id=subscription_id,
        user_id=user_id,
    )
    return await _view(db, subscription) if subscription is not None else None


async def get_owned_subscription_model(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Subscription | None:
    return cast(
        Subscription | None,
        await db.scalar(
            select(Subscription).where(
                Subscription.id == subscription_id,
                Subscription.user_id == user_id,
            )
        ),
    )


async def update_subscription(
    db: AsyncSession,
    *,
    subscription: Subscription,
    name: str | None,
    enabled: bool | None,
) -> None:
    if name is not None:
        subscription.name = name.strip()
    if enabled is not None:
        subscription.enabled = enabled
    await db.flush()
    watch_ids = list(
        (
            await db.scalars(
                select(SubscriptionWatch.source_watch_id).where(
                    SubscriptionWatch.subscription_id == subscription.id
                )
            )
        ).all()
    )
    for watch_id in watch_ids:
        await _sync_watch_enabled(db, watch_id)


async def delete_subscription(
    db: AsyncSession,
    *,
    subscription: Subscription,
) -> None:
    watch_ids = list(
        (
            await db.scalars(
                select(SubscriptionWatch.source_watch_id).where(
                    SubscriptionWatch.subscription_id == subscription.id
                )
            )
        ).all()
    )
    await db.delete(subscription)
    await db.flush()
    for watch_id in watch_ids:
        await _sync_watch_enabled(db, watch_id)


async def _view(db: AsyncSession, subscription: Subscription) -> SubscriptionView:
    platform = cast(
        str | None,
        await db.scalar(
            select(SubscriptionSource.source_platform).where(
                SubscriptionSource.subscription_id == subscription.id
            )
        ),
    )
    journal = cast(
        Journal | None,
        await db.scalar(
            select(Journal)
            .join(SubscriptionJournal, SubscriptionJournal.journal_id == Journal.id)
            .where(SubscriptionJournal.subscription_id == subscription.id)
        ),
    )
    watch_id = cast(
        int | None,
        await db.scalar(
            select(SubscriptionWatch.source_watch_id).where(
                SubscriptionWatch.subscription_id == subscription.id
            )
        ),
    )
    if platform is None or journal is None or watch_id is None:
        raise RuntimeError("Subscription bindings are incomplete")
    issns = list(
        (
            await db.scalars(
                select(JournalISSN.issn)
                .where(JournalISSN.journal_id == journal.id)
                .order_by(JournalISSN.issn)
            )
        ).all()
    )
    return SubscriptionView(
        id=subscription.id,
        name=subscription.name,
        enabled=subscription.enabled,
        source_platform=platform,
        journal_id=journal.id,
        journal_name=journal.display_name,
        canonical_issn=journal.canonical_issn,
        issns=issns,
        source_watch_id=watch_id,
        created_at=subscription.created_at,
        updated_at=subscription.updated_at,
    )


async def _sync_watch_enabled(db: AsyncSession, watch_id: int) -> None:
    enabled_bindings = await db.scalar(
        select(func.count())
        .select_from(SubscriptionWatch)
        .join(Subscription, Subscription.id == SubscriptionWatch.subscription_id)
        .where(SubscriptionWatch.source_watch_id == watch_id, Subscription.enabled.is_(True))
    )
    watch = await db.get(SourceWatch, watch_id)
    if watch is not None:
        watch.enabled = bool(enabled_bindings)
        await db.flush()
