import uuid
from datetime import timedelta

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import CatalogJournal
from app.core.config import Settings
from app.models.journal import Journal, JournalISSN
from app.models.source_watch import SourceCheckpoint, SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription, SubscriptionJournal, SubscriptionSource
from app.repositories.subscriptions import (
    SubscriptionView,
    get_subscription,
    replace_subscription_configuration,
)
from app.repositories.taxonomy import upsert_arxiv_category_path
from app.security.sessions import utc_now
from app.services.arxiv_catalog import ArxivCategory, resolve_arxiv_categories


class JournalIdentityConflictError(RuntimeError):
    pass


async def resolve_journal(db: AsyncSession, *, journal: CatalogJournal) -> Journal:
    for alias in journal.aliases:
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:issn, 0))"),
            {"issn": alias.issn},
        )
    journal_ids = set(
        (
            await db.scalars(
                select(JournalISSN.journal_id).where(
                    JournalISSN.issn.in_([alias.issn for alias in journal.aliases])
                )
            )
        ).all()
    )
    if len(journal_ids) > 1:
        raise JournalIdentityConflictError("ISSN aliases already identify different journals")
    if journal_ids:
        journal_model = await db.get(Journal, journal_ids.pop())
        if journal_model is None:
            raise JournalIdentityConflictError("Journal identity disappeared during resolution")
        journal_model.display_name = journal.title
        journal_model.publisher = journal.publisher
        journal_model.canonical_issn = journal.canonical_issn
    else:
        journal_model = Journal(
            display_name=journal.title,
            publisher=journal.publisher,
            canonical_issn=journal.canonical_issn,
        )
        db.add(journal_model)
        await db.flush()
    for alias in journal.aliases:
        await db.execute(
            insert(JournalISSN)
            .values(
                issn=alias.issn,
                journal_id=journal_model.id,
                media_type=alias.media_type,
                source="crossref",
            )
            .on_conflict_do_nothing(index_elements=[JournalISSN.issn])
        )
    resolved_ids = set(
        (
            await db.scalars(
                select(JournalISSN.journal_id).where(
                    JournalISSN.issn.in_([alias.issn for alias in journal.aliases])
                )
            )
        ).all()
    )
    if resolved_ids != {journal_model.id}:
        raise JournalIdentityConflictError("ISSN alias reconciliation failed")
    return journal_model


async def ensure_journal_watches(
    db: AsyncSession,
    *,
    journal_id: int,
    settings: Settings,
    preview_lease: bool,
) -> dict[str, int]:
    now = utc_now()
    lease_until = now + timedelta(minutes=15) if preview_lease else None
    result: dict[str, int] = {}
    for platform, interval in (
        ("crossref", 3600),
        ("openalex", settings.openalex_poll_interval_seconds),
    ):
        values: dict[str, object] = {
            "source_platform": platform,
            "watch_type": "journal",
            "condition_key": f"journal:{journal_id}",
            "journal_id": journal_id,
            "poll_interval_seconds": interval,
            "next_run_at": now,
            "enabled": True,
        }
        updates: dict[str, object] = {
            "enabled": True,
            "journal_id": journal_id,
            "poll_interval_seconds": interval,
            "next_run_at": now,
        }
        if lease_until is not None:
            values["preview_lease_until"] = lease_until
            updates["preview_lease_until"] = lease_until
        watch_id = await db.scalar(
            insert(SourceWatch)
            .values(**values)
            .on_conflict_do_update(
                constraint="uq_source_watch_identity",
                set_=updates,
            )
            .returning(SourceWatch.id)
        )
        if watch_id is None:
            raise RuntimeError("Could not resolve source watch")
        result[platform] = int(watch_id)
        checkpoint_values: dict[str, object] = {
            "source_watch_id": watch_id,
            "consecutive_errors": 0,
            "bootstrap_complete": False,
        }
        if platform == "crossref":
            checkpoint_values["high_water_updated_at"] = now - timedelta(
                days=settings.crossref_initial_lookback_days
            )
        await db.execute(
            insert(SourceCheckpoint)
            .values(**checkpoint_values)
            .on_conflict_do_nothing(index_elements=[SourceCheckpoint.source_watch_id])
        )
    return result


async def create_configured_journal_subscription(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    name: str,
    journal: CatalogJournal,
    include_keywords: list[str],
    exclude_keywords: list[str],
    taxonomy_node_ids: list[int],
    timezone: str,
    daily_item_limit: int,
    settings: Settings,
) -> SubscriptionView:
    journal_model = await resolve_journal(db, journal=journal)
    watches = await ensure_journal_watches(
        db,
        journal_id=journal_model.id,
        settings=settings,
        preview_lease=False,
    )
    subscription = Subscription(
        user_id=user_id,
        name=name.strip(),
        subscription_type="journal",
        enabled=True,
        timezone=timezone,
        daily_item_limit=daily_item_limit,
        configuration_status="needs_filters",
        filter_version=0,
    )
    db.add(subscription)
    await db.flush()
    db.add_all(
        [
            SubscriptionSource(subscription_id=subscription.id, source_platform="crossref"),
            SubscriptionSource(subscription_id=subscription.id, source_platform="openalex"),
            SubscriptionJournal(subscription_id=subscription.id, journal_id=journal_model.id),
            *[
                SubscriptionWatch(subscription_id=subscription.id, source_watch_id=watch_id)
                for watch_id in watches.values()
            ],
        ]
    )
    await replace_subscription_configuration(
        db,
        subscription=subscription,
        include_keywords=include_keywords,
        exclude_keywords=exclude_keywords,
        taxonomy_node_ids=taxonomy_node_ids,
        timezone=timezone,
        daily_item_limit=daily_item_limit,
    )
    await db.commit()
    result = await get_subscription(db, subscription_id=subscription.id, user_id=user_id)
    if result is None:
        raise RuntimeError("Created subscription could not be loaded")
    return result


async def ensure_arxiv_category_watches(
    db: AsyncSession,
    *,
    categories: tuple[ArxivCategory, ...],
    settings: Settings,
    preview_lease: bool,
) -> tuple[dict[str, int], list[int]]:
    now = utc_now()
    lease_until = now + timedelta(minutes=15) if preview_lease else None
    watches: dict[str, int] = {}
    taxonomy_ids: list[int] = []
    for category in categories:
        path = await upsert_arxiv_category_path(db, category=category)
        taxonomy_ids.append(path.category_id)
        values: dict[str, object] = {
            "source_platform": "arxiv",
            "watch_type": "category",
            "condition_key": f"category:{category.code}",
            "journal_id": None,
            "poll_interval_seconds": settings.arxiv_poll_interval_seconds,
            "next_run_at": now,
            "enabled": settings.arxiv_live_enabled,
        }
        updates: dict[str, object] = {
            "enabled": settings.arxiv_live_enabled,
            "poll_interval_seconds": settings.arxiv_poll_interval_seconds,
            "next_run_at": now,
        }
        if lease_until is not None:
            values["preview_lease_until"] = lease_until
            updates["preview_lease_until"] = lease_until
        watch_id = await db.scalar(
            insert(SourceWatch)
            .values(**values)
            .on_conflict_do_update(
                constraint="uq_source_watch_identity",
                set_=updates,
            )
            .returning(SourceWatch.id)
        )
        if watch_id is None:
            raise RuntimeError("Could not resolve arXiv category watch")
        watches[category.code] = int(watch_id)
        await db.execute(
            insert(SourceCheckpoint)
            .values(
                source_watch_id=watch_id,
                high_water_oai_date=now.date()
                - timedelta(days=settings.arxiv_initial_lookback_days),
                consecutive_errors=0,
                bootstrap_complete=False,
            )
            .on_conflict_do_nothing(index_elements=[SourceCheckpoint.source_watch_id])
        )
    return watches, taxonomy_ids


async def create_configured_preprint_subscription(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    name: str,
    category_codes: list[str],
    include_keywords: list[str],
    exclude_keywords: list[str],
    timezone: str,
    daily_item_limit: int,
    settings: Settings,
    match_mode: str = "broad",
) -> SubscriptionView:
    categories = resolve_arxiv_categories(category_codes)
    watches, taxonomy_ids = await ensure_arxiv_category_watches(
        db,
        categories=categories,
        settings=settings,
        preview_lease=False,
    )
    subscription = Subscription(
        user_id=user_id,
        name=name.strip(),
        subscription_type="preprint",
        match_mode=match_mode,
        enabled=True,
        timezone=timezone,
        daily_item_limit=daily_item_limit,
        configuration_status="needs_filters",
        filter_version=0,
    )
    db.add(subscription)
    await db.flush()
    db.add_all(
        [
            SubscriptionSource(subscription_id=subscription.id, source_platform="arxiv"),
            *[
                SubscriptionWatch(subscription_id=subscription.id, source_watch_id=watch_id)
                for watch_id in watches.values()
            ],
        ]
    )
    await replace_subscription_configuration(
        db,
        subscription=subscription,
        include_keywords=include_keywords,
        exclude_keywords=exclude_keywords,
        taxonomy_node_ids=taxonomy_ids,
        timezone=timezone,
        daily_item_limit=daily_item_limit,
        match_mode=match_mode,
    )
    await db.commit()
    result = await get_subscription(db, subscription_id=subscription.id, user_id=user_id)
    if result is None:
        raise RuntimeError("Created preprint subscription could not be loaded")
    return result


async def create_journal_subscription(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    name: str,
    journal: CatalogJournal,
    settings: Settings,
) -> SubscriptionView:
    journal_model = await resolve_journal(db, journal=journal)
    watches = await ensure_journal_watches(
        db,
        journal_id=journal_model.id,
        settings=settings,
        preview_lease=False,
    )
    subscription = Subscription(
        user_id=user_id, name=name.strip(), subscription_type="journal", enabled=True
    )
    db.add(subscription)
    await db.flush()
    db.add_all(
        [
            SubscriptionSource(subscription_id=subscription.id, source_platform="crossref"),
            SubscriptionJournal(subscription_id=subscription.id, journal_id=journal_model.id),
            SubscriptionWatch(
                subscription_id=subscription.id,
                source_watch_id=watches["crossref"],
            ),
        ]
    )
    await db.commit()
    result = await get_subscription(db, subscription_id=subscription.id, user_id=user_id)
    if result is None:
        raise RuntimeError("Created subscription could not be loaded")
    return result
