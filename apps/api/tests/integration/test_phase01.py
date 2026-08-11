import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select, text

from app.adapters.base import CatalogJournal, JournalAlias, RawPaper, SourcePage
from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.main import create_app
from app.models.journal import Journal
from app.models.paper import Paper, PaperAuthor, PaperKeyword, PaperSourceRecord
from app.models.source_watch import SourceWatch
from app.models.subscription import Subscription
from app.models.user import User
from app.repositories.papers import get_subscription_feed
from app.repositories.subscriptions import SubscriptionView, get_subscription
from app.repositories.watches import complete_window, get_watch_context, prepare_window
from app.services.ingestion import upsert_crossref_paper
from app.services.normalization import normalize_crossref_paper
from app.services.watch import create_journal_subscription
from app.tasks import source as source_tasks

pytestmark = pytest.mark.integration


async def _reset(settings: Settings) -> None:
    engine = create_database_engine(settings.database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "TRUNCATE feed_items, daily_feeds, subscription_matches, "
                    "subscription_taxonomy_filters, subscription_filters, paper_topics, "
                    "taxonomy_nodes, paper_id_aliases, paper_identifiers, "
                    "journal_source_identifiers, task_failures, paper_keywords, paper_authors, "
                    "paper_source_records, papers, source_checkpoints, subscription_watches, "
                    "source_watches, subscription_journals, subscription_sources, subscriptions, "
                    "journal_issns, journals, user_sessions, users RESTART IDENTITY CASCADE"
                )
            )
    finally:
        await engine.dispose()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis.flushdb()
    finally:
        await redis.aclose()


async def test_auth_session_csrf_rotation_and_revocation() -> None:
    settings = Settings()
    await _reset(settings)
    app = create_app(settings)
    password = "A sufficiently long test phrase 42!"  # noqa: S105

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://api",
        ) as client:
            csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
            first = await client.post(
                "/api/v1/auth/register",
                json={"email": "Person@Example.com", "password": password},
                headers={"x-csrf-token": csrf},
            )
            csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
            duplicate = await client.post(
                "/api/v1/auth/register",
                json={"email": "person@example.com", "password": password},
                headers={"x-csrf-token": csrf},
            )
            assert first.status_code == duplicate.status_code == 202
            assert first.json() == duplicate.json()

            csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": "person@example.com", "password": password},
                headers={"x-csrf-token": csrf},
            )
            assert login.status_code == 200
            authenticated_csrf = login.json()["csrf_token"]
            assert settings.session_cookie_name in client.cookies
            assert settings.pre_session_cookie_name not in client.cookies
            assert (await client.get("/api/v1/auth/me")).json()["email"] == "person@example.com"

            rejected = await client.post(
                "/api/v1/auth/logout",
                headers={"x-csrf-token": authenticated_csrf, "origin": "https://attacker.invalid"},
            )
            assert rejected.status_code == 403
            refreshed = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
            logout = await client.post(
                "/api/v1/auth/logout",
                headers={"x-csrf-token": refreshed},
            )
            assert logout.status_code == 204
            assert (await client.get("/api/v1/auth/me")).status_code == 401

            failures: list[int] = []
            for _ in range(6):
                csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
                attempt = await client.post(
                    "/api/v1/auth/login",
                    json={"email": "rate-limit@example.com", "password": password},
                    headers={"x-csrf-token": csrf},
                )
                failures.append(attempt.status_code)
            assert failures == [401, 401, 401, 401, 401, 429]


async def test_aliases_share_watch_and_ingestion_is_idempotent() -> None:
    settings = Settings()
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    first_id = uuid.uuid4()
    second_id = uuid.uuid4()
    try:
        async with session_factory() as db:
            db.add_all(
                [
                    User(
                        id=first_id,
                        email="first@example.test",
                        password_hash=f"unused-{uuid.uuid4()}",
                    ),
                    User(
                        id=second_id,
                        email="second@example.test",
                        password_hash=f"unused-{uuid.uuid4()}",
                    ),
                ]
            )
            await db.commit()

        journal = CatalogJournal(
            title="Nature",
            publisher="Springer Nature",
            canonical_issn="1476-4687",
            aliases=(
                JournalAlias(issn="0028-0836", media_type="print"),
                JournalAlias(issn="1476-4687", media_type="electronic"),
            ),
        )

        async def create_for(user_id: uuid.UUID, name: str) -> SubscriptionView:
            async with session_factory() as db:
                return await create_journal_subscription(
                    db,
                    user_id=user_id,
                    name=name,
                    journal=journal,
                    settings=settings,
                )

        first_view, second_view = await asyncio.gather(
            create_for(first_id, "Nature print"),
            create_for(second_id, "Nature electronic"),
        )
        assert first_view.journal_id is not None
        assert first_view.journal_id == second_view.journal_id
        assert first_view.source_watch_id == second_view.source_watch_id

        normalized = normalize_crossref_paper(
            RawPaper(
                source_record_id="10.1000/idempotent",
                metadata={
                    "DOI": "10.1000/idempotent",
                    "title": ["Idempotent ingestion"],
                    "author": [{"given": "Ada", "family": "Lovelace"}],
                    "subject": ["Research"],
                    "published-online": {"date-parts": [[2026, 7, 31]]},
                },
            )
        )
        async with session_factory() as db:
            for _ in range(2):
                await upsert_crossref_paper(
                    db,
                    journal_id=first_view.journal_id,
                    paper=normalized,
                )
                await db.commit()
            assert await db.scalar(select(func.count()).select_from(Journal)) == 1
            assert await db.scalar(select(func.count()).select_from(SourceWatch)) == 2
            assert await db.scalar(select(func.count()).select_from(Subscription)) == 2
            assert await db.scalar(select(func.count()).select_from(Paper)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperSourceRecord)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperAuthor)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperKeyword)) == 1

            feed = await get_subscription_feed(
                db,
                subscription_id=first_view.id,
                user_id=first_id,
                limit=20,
                offset=0,
            )
            assert feed is not None and feed.total == 1
            assert feed.papers[0].official_url == "https://doi.org/10.1000/idempotent"
            assert (
                await get_subscription(
                    db,
                    subscription_id=first_view.id,
                    user_id=second_id,
                )
                is None
            )

            context = await get_watch_context(db, first_view.source_watch_id)
            assert context is not None
            original_high_water = context.checkpoint.high_water_updated_at
            pending_end = await prepare_window(db, context.checkpoint)
            await db.refresh(context.checkpoint)
            assert context.checkpoint.high_water_updated_at == original_high_water
            assert context.checkpoint.pending_window_end == pending_end
            await complete_window(db, context=context, window_end=pending_end)
            completed_context = await get_watch_context(db, first_view.source_watch_id)
            assert completed_context is not None
            assert completed_context.checkpoint.high_water_updated_at == pending_end
            assert completed_context.checkpoint.pending_window_end is None
            assert completed_context.checkpoint.last_success_at is not None
    finally:
        await engine.dispose()


async def test_poll_source_commits_rows_and_checkpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings()
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    user_id = uuid.uuid4()

    class FakeCrossrefClient:
        def __init__(self, *_: object, **__: object) -> None:
            pass

        async def __aenter__(self) -> "FakeCrossrefClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def get_works_page(self, **_: object) -> SourcePage:
            return SourcePage(
                items=(
                    RawPaper(
                        source_record_id="10.1000/worker-commit",
                        metadata={
                            "DOI": "10.1000/worker-commit",
                            "title": ["Worker transaction commit"],
                            "author": [{"given": "Ada", "family": "Lovelace"}],
                            "subject": ["Transactions"],
                            "indexed": {"date-time": "2026-07-31T00:00:00Z"},
                        },
                    ),
                ),
                failures=(),
                next_cursor=None,
                item_count=1,
                retrieved_at=datetime.now(UTC),
            )

    monkeypatch.setattr(source_tasks, "CrossrefClient", FakeCrossrefClient)
    monkeypatch.setattr(source_tasks, "get_settings", lambda: settings)

    try:
        async with session_factory() as db:
            db.add(
                User(
                    id=user_id,
                    email="worker-fixture@example.test",
                    password_hash=f"unused-{uuid.uuid4()}",
                )
            )
            await db.commit()
            subscription = await create_journal_subscription(
                db,
                user_id=user_id,
                name="Worker transaction fixture",
                journal=CatalogJournal(
                    title="Worker Journal",
                    publisher="Fixture Publisher",
                    canonical_issn="1476-4687",
                    aliases=(JournalAlias(issn="1476-4687", media_type="electronic"),),
                ),
                settings=settings,
            )
            original_context = await get_watch_context(db, subscription.source_watch_id)
            assert original_context is not None
            original_high_water = original_context.checkpoint.high_water_updated_at

        result = await source_tasks._poll_source(subscription.source_watch_id)
        assert result == {
            "status": "completed",
            "watch_id": subscription.source_watch_id,
            "pages": 1,
            "processed": 1,
            "failed": 0,
        }

        async with session_factory() as db:
            assert await db.scalar(select(func.count()).select_from(Paper)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperSourceRecord)) == 1
            completed = await get_watch_context(db, subscription.source_watch_id)
            assert completed is not None
            assert original_high_water is not None
            assert completed.checkpoint.high_water_updated_at is not None
            assert completed.checkpoint.high_water_updated_at > original_high_water
            assert completed.checkpoint.pending_window_end is None
            assert completed.checkpoint.last_success_at is not None
    finally:
        await engine.dispose()
