import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import delete, func, select, text

from app.adapters.base import CatalogJournal, JournalAlias, RawPaper, SourcePage
from app.adapters.openalex import OpenAlexSource
from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.main import create_app
from app.models.feed import FeedItem
from app.models.journal import Journal, JournalISSN
from app.models.paper import Paper, PaperAuthor, PaperKeyword, PaperSourceRecord
from app.models.paper_identity import PaperIdAlias, PaperIdentifier
from app.models.source_watch import SourceWatch
from app.models.subscription import Subscription
from app.models.subscription_match import SubscriptionMatch
from app.models.taxonomy import PaperTopic
from app.models.user import User
from app.repositories.feeds import ensure_daily_feed, get_aggregate_feed
from app.repositories.matches import recompute_subscription_matches
from app.repositories.paper_identity import resolve_paper_alias, resolve_paper_identity
from app.repositories.papers import build_paper_response
from app.repositories.taxonomy import upsert_taxonomy_path
from app.services.feeds import (
    ensure_user_latest_feeds,
    materialize_feed,
    refresh_subscription_feed,
)
from app.services.ingestion import upsert_crossref_paper
from app.services.matching import CLASSIFIER_VERSION
from app.services.normalization import NormalizedAuthor, NormalizedPaper
from app.services.watch import create_configured_journal_subscription
from app.tasks import source as source_tasks
from app.tasks.celery_app import celery_app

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


async def test_preview_csrf_and_phase02_ownership(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(openalex_api_key="fixture-key")
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    sent_tasks: list[tuple[str, list[object] | None]] = []
    monkeypatch.setattr(
        celery_app,
        "send_task",
        lambda name, args=None, **_: sent_tasks.append((name, args)),
    )
    try:
        async with session_factory() as db:
            journal = Journal(
                display_name="Journal of Open Source Software",
                publisher="Open Journals",
                canonical_issn="2475-9066",
            )
            db.add(journal)
            await db.flush()
            db.add(
                JournalISSN(
                    issn="2475-9066",
                    journal_id=journal.id,
                    media_type="electronic",
                    source="crossref",
                )
            )
            taxonomy = await upsert_taxonomy_path(
                db,
                domain={"source_id": "domains/3", "display_name": "Physical Sciences"},
                field={"source_id": "fields/17", "display_name": "Computer Science"},
                subfield={
                    "source_id": "subfields/1702",
                    "display_name": "Artificial Intelligence",
                },
                topic={"source_id": "T1", "display_name": "Machine Learning"},
            )
            await db.commit()

        app = create_app(settings)
        transport = ASGITransport(app=app)
        async with app.router.lifespan_context(app):
            async with (
                AsyncClient(transport=transport, base_url="http://api") as first,
                AsyncClient(transport=transport, base_url="http://api") as second,
            ):

                async def register_and_login(client: AsyncClient, email: str) -> str:
                    password = "A sufficiently long phase two phrase 42!"  # noqa: S105
                    csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
                    registered = await client.post(
                        "/api/v1/auth/register",
                        json={"email": email, "password": password},
                        headers={"x-csrf-token": csrf},
                    )
                    assert registered.status_code == 202
                    csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
                    login = await client.post(
                        "/api/v1/auth/login",
                        json={"email": email, "password": password},
                        headers={"x-csrf-token": csrf},
                    )
                    assert login.status_code == 200
                    return str(login.json()["csrf_token"])

                first_csrf = await register_and_login(first, "phase02-first@example.com")
                await register_and_login(second, "phase02-second@example.com")
                body = {
                    "journal_issn": "2475-9066",
                    "include_keywords": ["machine learning"],
                    "exclude_keywords": ["editorial"],
                    "taxonomy_node_ids": [taxonomy.topic_id],
                    "timezone": "UTC",
                    "daily_item_limit": 20,
                }
                missing_csrf = await first.post("/api/v1/subscriptions/preview", json=body)
                assert missing_csrf.status_code == 403
                bad_origin = await first.post(
                    "/api/v1/subscriptions/preview",
                    json=body,
                    headers={
                        "x-csrf-token": first_csrf,
                        "origin": "https://attacker.invalid",
                    },
                )
                assert bad_origin.status_code == 403
                preview = await first.post(
                    "/api/v1/subscriptions/preview",
                    json=body,
                    headers={"x-csrf-token": first_csrf},
                )
                assert preview.status_code == 200
                assert preview.json()["sync_state"] == "syncing"
                assert preview.json()["is_complete"] is False
                created = await first.post(
                    "/api/v1/subscriptions",
                    json={**body, "name": "Owned subscription"},
                    headers={"x-csrf-token": first_csrf},
                )
                assert created.status_code == 201
                subscription_id = created.json()["id"]
                assert (
                    await second.get(f"/api/v1/subscriptions/{subscription_id}")
                ).status_code == 404
                assert (
                    await second.get(f"/api/v1/subscriptions/{subscription_id}/records")
                ).status_code == 404
                assert (
                    await second.get(
                        "/api/v1/feeds/latest",
                        params={"subscription_id": subscription_id},
                    )
                ).status_code == 404
                assert {name for name, _ in sent_tasks} >= {
                    "source.poll",
                    "subscription.match",
                }
    finally:
        await engine.dispose()


async def test_openalex_worker_match_and_feed_are_durable_and_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(openalex_api_key="fixture-key")
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    user_id = uuid.uuid4()

    class FakeOpenAlexClient:
        def __init__(self, *_: object, **__: object) -> None:
            pass

        async def __aenter__(self) -> "FakeOpenAlexClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def get_source_by_issn(self, _: str) -> OpenAlexSource:
            return OpenAlexSource(
                source_id="S4210214273",
                display_name="Journal of Open Source Software",
                issn_l="2475-9066",
                issns=("2475-9066",),
                source_type="journal",
            )

        async def get_works_page(self, **_: object) -> SourcePage:
            return SourcePage(
                items=(
                    RawPaper(
                        source_record_id="W123456",
                        metadata={
                            "id": "W123456",
                            "doi": None,
                            "title": "Machine learning for open research",
                            "publication_date": "2026-08-01",
                            "type": "article",
                            "authorships": [
                                {
                                    "author_position": "first",
                                    "author": {
                                        "id": "https://openalex.org/A1",
                                        "display_name": "Ada Lovelace",
                                        "orcid": None,
                                    },
                                    "institutions": [{"display_name": "Public University"}],
                                }
                            ],
                            "topics": [
                                {
                                    "topic": {
                                        "source_id": "T1",
                                        "display_name": "Machine Learning",
                                    },
                                    "domain": {
                                        "source_id": "domains/3",
                                        "display_name": "Physical Sciences",
                                    },
                                    "field": {
                                        "source_id": "fields/17",
                                        "display_name": "Computer Science",
                                    },
                                    "subfield": {
                                        "source_id": "subfields/1702",
                                        "display_name": "Artificial Intelligence",
                                    },
                                    "score": 0.91,
                                }
                            ],
                            "keywords": [
                                {"id": "k1", "display_name": "Machine Learning", "score": 0.8}
                            ],
                            "created_date": "2026-08-01T00:00:00",
                            "updated_date": "2026-08-01T01:00:00Z",
                        },
                    ),
                ),
                failures=(),
                next_cursor=None,
                item_count=1,
                retrieved_at=datetime.now(UTC),
            )

    sent_tasks: list[tuple[str, list[object] | None]] = []
    monkeypatch.setattr(source_tasks, "OpenAlexClient", FakeOpenAlexClient)
    monkeypatch.setattr(source_tasks, "get_settings", lambda: settings)
    monkeypatch.setattr(source_tasks, "_dispatch_paper_matches", lambda _: None)
    monkeypatch.setattr(
        celery_app,
        "send_task",
        lambda name, args=None, **_: sent_tasks.append((name, args)),
    )

    try:
        async with session_factory() as db:
            db.add(
                User(
                    id=user_id,
                    email="phase02@example.test",
                    password_hash=f"unused-{uuid.uuid4()}",
                )
            )
            await db.flush()
            taxonomy = await upsert_taxonomy_path(
                db,
                domain={"source_id": "domains/3", "display_name": "Physical Sciences"},
                field={"source_id": "fields/17", "display_name": "Computer Science"},
                subfield={
                    "source_id": "subfields/1702",
                    "display_name": "Artificial Intelligence",
                },
                topic={"source_id": "T1", "display_name": "Machine Learning"},
            )
            await db.commit()
            subscription = await create_configured_journal_subscription(
                db,
                user_id=user_id,
                name="Open research ML",
                journal=CatalogJournal(
                    title="Journal of Open Source Software",
                    publisher="Open Journals",
                    canonical_issn="2475-9066",
                    aliases=(JournalAlias(issn="2475-9066", media_type="electronic"),),
                ),
                include_keywords=["machine learning"],
                exclude_keywords=[],
                taxonomy_node_ids=[taxonomy.topic_id],
                timezone="UTC",
                daily_item_limit=20,
                settings=settings,
            )
            openalex_watch_id = await db.scalar(
                select(SourceWatch.id).where(
                    SourceWatch.journal_id == subscription.journal_id,
                    SourceWatch.source_platform == "openalex",
                )
            )
            assert openalex_watch_id is not None

        first = await source_tasks._poll_source(openalex_watch_id)
        second = await source_tasks._poll_source(openalex_watch_id)
        assert first["status"] == second["status"] == "completed"
        assert any(name == "subscription.match" for name, _ in sent_tasks)

        async with session_factory() as db:
            assert await db.scalar(select(func.count()).select_from(Paper)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperSourceRecord)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperIdentifier)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperAuthor)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperKeyword)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperTopic)) == 1
            matched = await recompute_subscription_matches(db, subscription_id=subscription.id)
            assert matched == 1
            assert await db.scalar(select(func.count()).select_from(SubscriptionMatch)) == 1
            subscription_model = await db.get(Subscription, subscription.id)
            assert subscription_model is not None
            current_date = datetime.now(UTC).date()
            feed = await ensure_daily_feed(
                db,
                subscription=subscription_model,
                feed_date=current_date,
                classifier_version=CLASSIFIER_VERSION,
            )
            await db.flush()
            assert await materialize_feed(db, daily_feed_id=feed.id) == 1
            previous_feed = await ensure_daily_feed(
                db,
                subscription=subscription_model,
                feed_date=current_date - timedelta(days=1),
                classifier_version=CLASSIFIER_VERSION,
            )
            await db.flush()
            assert await materialize_feed(db, daily_feed_id=previous_feed.id) == 1
            await db.commit()
            second_subscription = await create_configured_journal_subscription(
                db,
                user_id=user_id,
                name="Second ML lens",
                journal=CatalogJournal(
                    title="Journal of Open Source Software",
                    publisher="Open Journals",
                    canonical_issn="2475-9066",
                    aliases=(JournalAlias(issn="2475-9066", media_type="electronic"),),
                ),
                include_keywords=["machine learning"],
                exclude_keywords=[],
                taxonomy_node_ids=[taxonomy.topic_id],
                timezone="UTC",
                daily_item_limit=20,
                settings=settings,
            )
            assert (
                await recompute_subscription_matches(db, subscription_id=second_subscription.id)
                == 1
            )
            second_model = await db.get(Subscription, second_subscription.id)
            assert second_model is not None
            second_feed = await ensure_daily_feed(
                db,
                subscription=second_model,
                feed_date=current_date,
                classifier_version=CLASSIFIER_VERSION,
            )
            await db.flush()
            assert await materialize_feed(db, daily_feed_id=second_feed.id) == 1
            await db.commit()
            latest = await get_aggregate_feed(
                db,
                user_id=user_id,
                feed_date=None,
                subscription_id=subscription.id,
            )
            assert latest is not None
            assert latest.feed_dates == (current_date,)
            aggregate = await get_aggregate_feed(
                db,
                user_id=user_id,
                feed_date=None,
                subscription_id=None,
            )
            assert aggregate is not None
            assert len(aggregate.papers) == 1
            assert len(aggregate.papers[0].matches) == 2
            current_feed_id = feed.id

            # A classifier-version bump must queue a full subscription refresh, not
            # materialize an empty feed before the new-version matches exist.
            legacy_matches = list(
                (
                    await db.scalars(
                        select(SubscriptionMatch).where(
                            SubscriptionMatch.subscription_id == subscription.id,
                            SubscriptionMatch.classifier_version == CLASSIFIER_VERSION,
                        )
                    )
                ).all()
            )
            assert len(legacy_matches) == 1
            legacy_matches[0].classifier_version = "ruleset-2026-08-01-v1"
            feed.classifier_version = "ruleset-2026-08-01-v1"
            feed.status = "ready"
            await db.execute(delete(FeedItem).where(FeedItem.daily_feed_id == feed.id))
            await db.commit()
            refresh_targets = await ensure_user_latest_feeds(
                db,
                user_id=user_id,
                subscription_id=subscription.id,
            )
            assert refresh_targets == [subscription.id]
            refresh = await refresh_subscription_feed(
                db,
                subscription_id=subscription.id,
            )
            assert refresh.matched == 1
            assert refresh.feed_id == feed.id
            assert refresh.items == 1
            await db.commit()

        async def replay_feed() -> int:
            async with session_factory() as replay_db:
                count = await materialize_feed(replay_db, daily_feed_id=current_feed_id)
                await replay_db.commit()
                return count

        replayed = await asyncio.gather(replay_feed(), replay_feed())
        assert list(replayed) == [1, 1]

        async with session_factory() as db:
            assert await db.scalar(select(func.count()).select_from(FeedItem)) == 3
            paper = await db.scalar(select(Paper))
            assert paper is not None
            response = await build_paper_response(db, paper)
            assert response.doi is None
            assert response.official_url == "https://openalex.org/W123456"
            assert response.topics[0].topic_name == "Machine Learning"
    finally:
        await engine.dispose()


async def test_identity_merge_and_crossref_replay_preserve_openalex_evidence() -> None:
    settings = Settings(openalex_api_key="fixture-key")
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    now = datetime.now(UTC)
    try:
        async with session_factory() as db:
            journal = Journal(
                display_name="Journal of Open Source Software",
                publisher="Open Journals",
                canonical_issn="2475-9066",
            )
            db.add(journal)
            await db.flush()
            crossref_paper = Paper(
                doi="10.21105/joss.00001",
                title="Canonical publication title",
                normalized_title="canonical publication title",
                journal_id=journal.id,
                container_title=journal.display_name,
                work_type="journal-article",
                issued_date="2026-08-01",
                published_date=None,
                published_online_date="2026-08-01",
                published_print_date=None,
                volume="1",
                issue="1",
                pages=None,
                article_number="1",
                official_url="https://doi.org/10.21105/joss.00001",
                first_seen_at=now,
                last_verified_at=now,
                updated_at=now,
            )
            openalex_paper = Paper(
                doi=None,
                title="Index title",
                normalized_title="index title",
                journal_id=journal.id,
                container_title=None,
                work_type="article",
                issued_date=None,
                published_date="2026-08-01",
                published_online_date=None,
                published_print_date=None,
                volume=None,
                issue=None,
                pages=None,
                article_number=None,
                official_url="https://openalex.org/W123456",
                first_seen_at=now,
                last_verified_at=now,
                updated_at=now,
            )
            db.add_all([crossref_paper, openalex_paper])
            await db.flush()
            db.add_all(
                [
                    PaperIdentifier(
                        paper_id=crossref_paper.id,
                        scheme="doi",
                        normalized_value="10.21105/joss.00001",
                        source_platform="crossref",
                    ),
                    PaperIdentifier(
                        paper_id=openalex_paper.id,
                        scheme="openalex",
                        normalized_value="W123456",
                        source_platform="openalex",
                    ),
                    PaperSourceRecord(
                        paper_id=openalex_paper.id,
                        source_platform="openalex",
                        source_record_id="W123456",
                        raw_metadata={"id": "W123456", "title": "Index title"},
                        source_created_at=now,
                        source_deposited_at=None,
                        source_indexed_at=None,
                        source_updated_at=now,
                        retrieved_at=now,
                    ),
                    PaperAuthor(
                        paper_id=openalex_paper.id,
                        author_order=0,
                        source_platform="openalex",
                        given_name=None,
                        family_name=None,
                        display_name="Index Author",
                        orcid=None,
                        affiliation="Public University",
                    ),
                    PaperKeyword(
                        paper_id=openalex_paper.id,
                        value="Machine Learning",
                        normalized_value="machine learning",
                        keyword_type="openalex_keyword",
                        source_platform="openalex",
                    ),
                ]
            )
            await db.commit()
            loser_id = openalex_paper.id
            survivor_id = crossref_paper.id
            journal_id = journal.id

        async with session_factory() as db:
            resolution = await resolve_paper_identity(
                db,
                source_platform="openalex",
                source_record_id="W123456",
                doi="10.21105/joss.00001",
            )
            assert resolution.paper_id == survivor_id
            assert resolution.merged_from == loser_id
            await db.commit()

        normalized = NormalizedPaper(
            doi="10.21105/joss.00001",
            title="Canonical publication title",
            normalized_title="canonical publication title",
            container_title="Journal of Open Source Software",
            work_type="journal-article",
            issued_date="2026-08-01",
            published_date=None,
            published_online_date="2026-08-01",
            published_print_date=None,
            volume="1",
            issue="1",
            pages=None,
            article_number="1",
            official_url="https://doi.org/10.21105/joss.00001",
            authors=(
                NormalizedAuthor(
                    order=0,
                    given_name="Publication",
                    family_name="Author",
                    display_name="Publication Author",
                    orcid=None,
                    affiliation=None,
                ),
            ),
            subjects=("Software",),
            source_created_at=now,
            source_deposited_at=now,
            source_indexed_at=now,
            raw_metadata={
                "DOI": "10.21105/joss.00001",
                "title": ["Canonical publication title"],
            },
        )
        async with session_factory() as db:
            await upsert_crossref_paper(db, journal_id=journal_id, paper=normalized)
            await db.commit()
            await upsert_crossref_paper(db, journal_id=journal_id, paper=normalized)
            await db.commit()

        async with session_factory() as db:
            assert await resolve_paper_alias(db, loser_id) == survivor_id
            assert await db.scalar(select(func.count()).select_from(Paper)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperIdAlias)) == 1
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(PaperAuthor)
                    .where(PaperAuthor.source_platform == "openalex")
                )
                == 1
            )
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(PaperKeyword)
                    .where(PaperKeyword.source_platform == "openalex")
                )
                == 1
            )
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(PaperAuthor)
                    .where(PaperAuthor.source_platform == "crossref")
                )
                == 1
            )
    finally:
        await engine.dispose()
