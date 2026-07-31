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
from app.repositories.subscriptions import SubscriptionView, get_subscription
from app.security.sessions import utc_now


class JournalIdentityConflictError(RuntimeError):
    pass


async def create_journal_subscription(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    name: str,
    journal: CatalogJournal,
    settings: Settings,
) -> SubscriptionView:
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

    now = utc_now()
    watch_id = await db.scalar(
        insert(SourceWatch)
        .values(
            source_platform="crossref",
            watch_type="journal",
            condition_key=f"journal:{journal_model.id}",
            journal_id=journal_model.id,
            poll_interval_seconds=3600,
            next_run_at=now,
            enabled=True,
        )
        .on_conflict_do_update(
            constraint="uq_source_watch_identity",
            set_={"enabled": True, "journal_id": journal_model.id, "next_run_at": now},
        )
        .returning(SourceWatch.id)
    )
    if watch_id is None:
        raise RuntimeError("Could not resolve source watch")
    await db.execute(
        insert(SourceCheckpoint)
        .values(
            source_watch_id=watch_id,
            high_water_updated_at=now - timedelta(days=settings.crossref_initial_lookback_days),
            consecutive_errors=0,
        )
        .on_conflict_do_nothing(index_elements=[SourceCheckpoint.source_watch_id])
    )

    subscription = Subscription(user_id=user_id, name=name.strip(), enabled=True)
    db.add(subscription)
    await db.flush()
    db.add_all(
        [
            SubscriptionSource(subscription_id=subscription.id, source_platform="crossref"),
            SubscriptionJournal(subscription_id=subscription.id, journal_id=journal_model.id),
            SubscriptionWatch(subscription_id=subscription.id, source_watch_id=watch_id),
        ]
    )
    await db.commit()
    result = await get_subscription(db, subscription_id=subscription.id, user_id=user_id)
    if result is None:
        raise RuntimeError("Created subscription could not be loaded")
    return result
