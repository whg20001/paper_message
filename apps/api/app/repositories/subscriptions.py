import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.journal import Journal, JournalISSN
from app.models.source_watch import SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription, SubscriptionJournal, SubscriptionSource
from app.models.subscription_filter import SubscriptionFilter, SubscriptionTaxonomyFilter
from app.models.taxonomy import TaxonomyNode
from app.security.sessions import utc_now
from app.services.matching import normalize_match_text


@dataclass(slots=True)
class SubscriptionView:
    id: uuid.UUID
    name: str
    enabled: bool
    subscription_type: str
    match_mode: str
    source_platforms: list[str]
    journal_id: int | None
    journal_name: str | None
    canonical_issn: str | None
    issns: list[str] | None
    source_watch_ids: list[int]
    filters: list[SubscriptionFilter]
    taxonomy_nodes: list[TaxonomyNode]
    timezone: str
    daily_item_limit: int
    filter_version: int
    configuration_status: str
    created_at: datetime
    updated_at: datetime

    @property
    def source_watch_id(self) -> int:
        return self.source_watch_ids[0]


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
    include_keywords: list[str] | None = None,
    exclude_keywords: list[str] | None = None,
    taxonomy_node_ids: list[int] | None = None,
    timezone: str | None = None,
    daily_item_limit: int | None = None,
    match_mode: str | None = None,
) -> bool:
    if name is not None:
        subscription.name = name.strip()
    if enabled is not None:
        subscription.enabled = enabled
    configuration_changed = await replace_subscription_configuration(
        db,
        subscription=subscription,
        include_keywords=include_keywords,
        exclude_keywords=exclude_keywords,
        taxonomy_node_ids=taxonomy_node_ids,
        timezone=timezone,
        daily_item_limit=daily_item_limit,
        match_mode=match_mode,
    )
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
    return configuration_changed


async def replace_subscription_configuration(
    db: AsyncSession,
    *,
    subscription: Subscription,
    include_keywords: list[str] | None,
    exclude_keywords: list[str] | None,
    taxonomy_node_ids: list[int] | None,
    timezone: str | None,
    daily_item_limit: int | None,
    match_mode: str | None = None,
) -> bool:
    existing_filters = list(
        (
            await db.scalars(
                select(SubscriptionFilter).where(
                    SubscriptionFilter.subscription_id == subscription.id
                )
            )
        ).all()
    )
    existing_taxonomy = set(
        (
            await db.scalars(
                select(SubscriptionTaxonomyFilter.taxonomy_node_id).where(
                    SubscriptionTaxonomyFilter.subscription_id == subscription.id
                )
            )
        ).all()
    )
    current_include = [
        item.raw_value for item in existing_filters if item.filter_type == "include_keyword"
    ]
    current_exclude = [
        item.raw_value for item in existing_filters if item.filter_type == "exclude_keyword"
    ]
    next_include = include_keywords if include_keywords is not None else current_include
    next_exclude = exclude_keywords if exclude_keywords is not None else current_exclude
    next_taxonomy = set(taxonomy_node_ids) if taxonomy_node_ids is not None else existing_taxonomy
    next_match_mode = match_mode if match_mode is not None else subscription.match_mode
    if next_match_mode not in {"broad", "focused"}:
        raise ValueError("Match mode must be broad or focused")
    if subscription.subscription_type != "preprint" and next_match_mode != "broad":
        raise ValueError("Focused matching is available only for preprint subscriptions")
    if next_match_mode == "focused" and not next_include:
        raise ValueError("Focused matching requires at least one include keyword")
    source_platform = "arxiv" if subscription.subscription_type == "preprint" else "openalex"
    if taxonomy_node_ids is not None or subscription.configuration_status == "needs_filters":
        if not next_taxonomy:
            raise ValueError("At least one taxonomy node is required")
        expected_node_type = "category" if source_platform == "arxiv" else None
        node_query = select(TaxonomyNode).where(
            TaxonomyNode.id.in_(next_taxonomy),
            TaxonomyNode.source_platform == source_platform,
            TaxonomyNode.active.is_(True),
        )
        if expected_node_type is not None:
            node_query = node_query.where(TaxonomyNode.node_type == expected_node_type)
        found_nodes = list((await db.scalars(node_query)).all())
        if {node.id for node in found_nodes} != next_taxonomy:
            raise ValueError("One or more taxonomy nodes are invalid")
    else:
        found_nodes = []

    semantic_changed = (
        [normalize_match_text(value) for value in next_include]
        != [normalize_match_text(value) for value in current_include]
        or [normalize_match_text(value) for value in next_exclude]
        != [normalize_match_text(value) for value in current_exclude]
        or next_taxonomy != existing_taxonomy
        or next_match_mode != subscription.match_mode
    )
    if (
        include_keywords is not None
        or exclude_keywords is not None
        or taxonomy_node_ids is not None
    ):
        await db.execute(
            delete(SubscriptionFilter).where(SubscriptionFilter.subscription_id == subscription.id)
        )
        await db.execute(
            delete(SubscriptionTaxonomyFilter).where(
                SubscriptionTaxonomyFilter.subscription_id == subscription.id
            )
        )
        for filter_type, values in (
            ("include_keyword", next_include),
            ("exclude_keyword", next_exclude),
        ):
            for value in values:
                db.add(
                    SubscriptionFilter(
                        subscription_id=subscription.id,
                        filter_type=filter_type,
                        raw_value=value,
                        normalized_value=normalize_match_text(value),
                    )
                )
        if not found_nodes and next_taxonomy:
            found_nodes = list(
                (
                    await db.scalars(
                        select(TaxonomyNode).where(
                            TaxonomyNode.id.in_(next_taxonomy),
                            TaxonomyNode.source_platform == source_platform,
                        )
                    )
                ).all()
            )
        for node in found_nodes:
            db.add(
                SubscriptionTaxonomyFilter(
                    subscription_id=subscription.id,
                    taxonomy_node_id=node.id,
                    display_name_snapshot=node.display_name,
                )
            )
    if match_mode is not None:
        subscription.match_mode = next_match_mode
    if timezone is not None:
        subscription.timezone = timezone
    if daily_item_limit is not None:
        subscription.daily_item_limit = daily_item_limit
    if next_taxonomy:
        subscription.configuration_status = "ready"
    if semantic_changed:
        subscription.filter_version = max(1, subscription.filter_version + 1)
    await db.flush()
    return semantic_changed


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
    platforms = list(
        (
            await db.scalars(
                select(SubscriptionSource.source_platform)
                .where(SubscriptionSource.subscription_id == subscription.id)
                .order_by(SubscriptionSource.source_platform)
            )
        ).all()
    )
    journal = cast(
        Journal | None,
        await db.scalar(
            select(Journal)
            .join(SubscriptionJournal, SubscriptionJournal.journal_id == Journal.id)
            .where(SubscriptionJournal.subscription_id == subscription.id)
        ),
    )
    watch_ids = list(
        (
            await db.scalars(
                select(SubscriptionWatch.source_watch_id)
                .where(SubscriptionWatch.subscription_id == subscription.id)
                .order_by(SubscriptionWatch.source_watch_id)
            )
        ).all()
    )
    if not platforms or not watch_ids:
        raise RuntimeError("Subscription bindings are incomplete")
    if subscription.subscription_type == "journal" and journal is None:
        raise RuntimeError("Journal subscription has no Journal binding")
    if subscription.subscription_type == "preprint" and journal is not None:
        raise RuntimeError("Preprint subscription has an unexpected Journal binding")
    issns = (
        list(
            (
                await db.scalars(
                    select(JournalISSN.issn)
                    .where(JournalISSN.journal_id == journal.id)
                    .order_by(JournalISSN.issn)
                )
            ).all()
        )
        if journal is not None
        else None
    )
    filters = list(
        (
            await db.scalars(
                select(SubscriptionFilter)
                .where(SubscriptionFilter.subscription_id == subscription.id)
                .order_by(SubscriptionFilter.filter_type, SubscriptionFilter.id)
            )
        ).all()
    )
    taxonomy_nodes = list(
        (
            await db.scalars(
                select(TaxonomyNode)
                .join(
                    SubscriptionTaxonomyFilter,
                    SubscriptionTaxonomyFilter.taxonomy_node_id == TaxonomyNode.id,
                )
                .where(SubscriptionTaxonomyFilter.subscription_id == subscription.id)
                .order_by(TaxonomyNode.node_type, TaxonomyNode.display_name)
            )
        ).all()
    )
    return SubscriptionView(
        id=subscription.id,
        name=subscription.name,
        enabled=subscription.enabled,
        subscription_type=subscription.subscription_type,
        match_mode=subscription.match_mode,
        source_platforms=platforms,
        journal_id=journal.id if journal is not None else None,
        journal_name=journal.display_name if journal is not None else None,
        canonical_issn=journal.canonical_issn if journal is not None else None,
        issns=issns,
        source_watch_ids=watch_ids,
        filters=filters,
        taxonomy_nodes=taxonomy_nodes,
        timezone=subscription.timezone,
        daily_item_limit=subscription.daily_item_limit,
        filter_version=subscription.filter_version,
        configuration_status=subscription.configuration_status,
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
        lease_active = (
            watch.preview_lease_until is not None and watch.preview_lease_until > utc_now()
        )
        watch.enabled = bool(enabled_bindings) or lease_active
        await db.flush()
