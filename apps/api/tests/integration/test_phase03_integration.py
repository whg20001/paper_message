import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select, text

from app.adapters.base import RawPaper, SourcePage
from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.main import create_app
from app.models.feed import FeedItem
from app.models.journal import Journal
from app.models.paper import Paper, PaperAuthor, PaperSourceRecord
from app.models.paper_identity import PaperIdentifier
from app.models.paper_relation import PaperRelation
from app.models.paper_version import PaperVersion
from app.models.source_watch import SourceCheckpoint, SourceWatch
from app.models.subscription import Subscription
from app.models.subscription_match import SubscriptionMatch
from app.models.user import User
from app.repositories.feeds import ensure_daily_feed, get_aggregate_feed
from app.repositories.matches import recompute_subscription_matches
from app.repositories.paper_identity import merge_papers
from app.repositories.papers import build_paper_response
from app.repositories.subscriptions import update_subscription
from app.repositories.watches import claim_due_watch_ids
from app.security.sessions import utc_now
from app.services.arxiv_catalog import resolve_arxiv_categories
from app.services.arxiv_ingestion import upsert_arxiv_paper
from app.services.arxiv_normalization import normalize_arxiv_paper
from app.services.feeds import materialize_feed
from app.services.preview import preview_preprint_subscription
from app.services.relations import recompute_publication_relations
from app.services.watch import (
    create_configured_preprint_subscription,
    ensure_arxiv_category_watches,
)
from app.tasks import source as source_tasks
from app.tasks.celery_app import celery_app

pytestmark = pytest.mark.integration


async def _reset(settings: Settings) -> None:
    engine = create_database_engine(settings.database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "TRUNCATE paper_relations, feed_items, daily_feeds, subscription_matches, "
                    "subscription_taxonomy_filters, subscription_filters, paper_topics, "
                    "paper_versions, taxonomy_nodes, paper_id_aliases, paper_identifiers, "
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


def _raw_preprint() -> RawPaper:
    return RawPaper(
        source_record_id="1501.00001",
        metadata={
            "id": "1501.00001",
            "title": "Safe preprint relation title",
            "authors": ["Ada Lovelace", "Grace Hopper"],
            "categories": ["cs.AI", "cs.LG"],
            "versions": [
                {
                    "version_label": "v1",
                    "version_number": 1,
                    "submitted_at": "Thu, 1 Jan 2015 00:00:00 GMT",
                },
                {
                    "version_label": "v2",
                    "version_number": 2,
                    "submitted_at": "Fri, 2 Jan 2015 00:00:00 GMT",
                },
            ],
            "related_doi": "10.1000/preprint-target",
            "source_status": "active",
            "oai_datestamp": "2026-08-01",
        },
    )


async def test_preprint_identity_revision_relation_match_and_feed_are_idempotent() -> None:
    settings = Settings(arxiv_max_windows_per_task=1)
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    try:
        async with session_factory() as db:
            db.add(
                User(
                    id=user_id,
                    email="phase03@example.test",
                    password_hash=f"unused-{uuid.uuid4()}",
                )
            )
            journal = Journal(
                display_name="Example Journal",
                publisher="Example Publisher",
                canonical_issn="1234-5679",
            )
            db.add(journal)
            await db.flush()
            article = Paper(
                doi="10.1000/preprint-target",
                title="Safe preprint relation title",
                normalized_title="safe preprint relation title",
                journal_id=journal.id,
                container_title=journal.display_name,
                work_type="journal-article",
                issued_date="2016-01-01",
                published_date="2016-01-01",
                published_online_date=None,
                published_print_date=None,
                volume=None,
                issue=None,
                pages=None,
                article_number=None,
                official_url="https://doi.org/10.1000/preprint-target",
                record_kind="journal_article",
                first_seen_at=now,
                last_verified_at=now,
                updated_at=now,
            )
            db.add(article)
            await db.flush()
            db.add_all(
                [
                    PaperIdentifier(
                        paper_id=article.id,
                        scheme="doi",
                        normalized_value=article.doi,
                        source_platform="crossref",
                    ),
                    PaperAuthor(
                        paper_id=article.id,
                        author_order=0,
                        source_platform="crossref",
                        given_name="Ada",
                        family_name="Lovelace",
                        display_name="Ada Lovelace",
                        orcid=None,
                        affiliation=None,
                    ),
                ]
            )
            await db.commit()
            subscription = await create_configured_preprint_subscription(
                db,
                user_id=user_id,
                name="AI preprints",
                category_codes=["cs.AI"],
                include_keywords=[],
                exclude_keywords=[],
                timezone="UTC",
                daily_item_limit=20,
                settings=settings,
            )
            normalized = normalize_arxiv_paper(_raw_preprint(), watched_category_code="cs.AI")
            first_id = await upsert_arxiv_paper(db, paper=normalized, settings=settings)
            second_id = await upsert_arxiv_paper(db, paper=normalized, settings=settings)
            assert first_id == second_id
            assert await recompute_publication_relations(db, paper_id=first_id) == 1
            assert await recompute_subscription_matches(db, subscription_id=subscription.id) == 1
            subscription_model = await db.get(Subscription, subscription.id)
            assert subscription_model is not None
            feed = await ensure_daily_feed(
                db,
                subscription=subscription_model,
                feed_date=now.date(),
                classifier_version="ruleset-2026-08-01-v2",
            )
            await db.flush()
            assert await materialize_feed(db, daily_feed_id=feed.id) == 1
            await db.commit()

        async with session_factory() as db:
            assert await db.scalar(select(func.count()).select_from(Paper)) == 2
            assert await db.scalar(select(func.count()).select_from(PaperVersion)) == 2
            assert await db.scalar(select(func.count()).select_from(PaperRelation)) == 1
            assert await db.scalar(select(func.count()).select_from(SubscriptionMatch)) == 1
            item = await db.scalar(select(FeedItem))
            assert item is not None and item.paper_version_id is not None
            preprint = await db.get(Paper, first_id)
            assert preprint is not None
            assert preprint.doi is None
            response = await build_paper_response(db, preprint)
            assert response.record_kind == "preprint"
            assert response.arxiv_id == "1501.00001"
            assert response.current_revision is not None
            assert response.current_revision.version_label == "v2"
            assert response.relations[0].status == "confirmed"
            assert response.relations[0].related_paper.id == article.id
            assert {category.code for category in response.categories} == {"cs.AI", "cs.LG"}
            assert (
                "abstract"
                not in str(
                    await db.scalar(
                        select(PaperSourceRecord.raw_metadata).where(
                            PaperSourceRecord.source_platform == "arxiv"
                        )
                    )
                ).casefold()
            )
            aggregate = await get_aggregate_feed(
                db, user_id=user_id, feed_date=now.date(), subscription_id=None
            )
            assert aggregate is not None
            assert aggregate.papers[0].selected_revision is not None
            assert aggregate.papers[0].selected_revision.version_label == "v2"
    finally:
        await engine.dispose()


async def test_focused_preprint_mode_filters_current_feed_and_preserves_history() -> None:
    settings = Settings()
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    try:
        async with session_factory() as db:
            db.add(
                User(
                    id=user_id,
                    email="phase03-focused@example.test",
                    password_hash=f"unused-{uuid.uuid4()}",
                )
            )
            await db.commit()
            subscription = await create_configured_preprint_subscription(
                db,
                user_id=user_id,
                name="Focused BCI preprints",
                category_codes=["cs.AI"],
                include_keywords=["safe preprint"],
                exclude_keywords=[],
                timezone="UTC",
                daily_item_limit=20,
                settings=settings,
                match_mode="focused",
            )
            paper = normalize_arxiv_paper(_raw_preprint(), watched_category_code="cs.AI")
            await upsert_arxiv_paper(db, paper=paper, settings=settings)
            assert await recompute_subscription_matches(db, subscription_id=subscription.id) == 1
            model = await db.get(Subscription, subscription.id)
            assert model is not None and model.match_mode == "focused"
            current = await ensure_daily_feed(
                db,
                subscription=model,
                feed_date=now.date(),
                classifier_version="ruleset-2026-08-01-v3",
            )
            historical = await ensure_daily_feed(
                db,
                subscription=model,
                feed_date=now.date() - timedelta(days=1),
                classifier_version="ruleset-2026-08-01-v3",
            )
            await db.flush()
            assert await materialize_feed(db, daily_feed_id=current.id) == 1
            assert await materialize_feed(db, daily_feed_id=historical.id) == 1
            await db.commit()

            assert await update_subscription(
                db,
                subscription=model,
                name=None,
                enabled=None,
                include_keywords=["speech recognition"],
                exclude_keywords=None,
                taxonomy_node_ids=None,
                timezone=None,
                daily_item_limit=None,
                match_mode="focused",
            )
            assert await recompute_subscription_matches(db, subscription_id=subscription.id) == 0
            refreshed = await ensure_daily_feed(
                db,
                subscription=model,
                feed_date=now.date(),
                classifier_version="ruleset-2026-08-01-v3",
            )
            assert refreshed.id == current.id
            assert await materialize_feed(db, daily_feed_id=refreshed.id) == 0
            await db.commit()

        async with session_factory() as db:
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(FeedItem)
                    .where(FeedItem.daily_feed_id == historical.id)
                )
                == 1
            )
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(FeedItem)
                    .where(FeedItem.daily_feed_id == current.id)
                )
                == 0
            )
            stored = await db.get(Subscription, subscription.id)
            assert stored is not None
            assert stored.filter_version == 2
            assert stored.match_mode == "focused"
    finally:
        await engine.dispose()


async def test_candidate_relation_target_merge_and_confirmed_upgrade() -> None:
    settings = Settings()
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    now = datetime.now(UTC)
    try:
        async with session_factory() as db:
            candidate_target = Paper(
                doi=None,
                title="Safe preprint relation title",
                normalized_title="safe preprint relation title",
                journal_id=None,
                container_title="Candidate Journal",
                work_type="journal-article",
                issued_date="2016-01-01",
                published_date="2016-01-01",
                published_online_date=None,
                published_print_date=None,
                volume=None,
                issue=None,
                pages=None,
                article_number=None,
                official_url="https://example.invalid/candidate",
                record_kind="journal_article",
                first_seen_at=now,
                last_verified_at=now,
                updated_at=now,
            )
            confirmed_target = Paper(
                doi="10.1000/preprint-target",
                title="Renamed formal publication",
                normalized_title="renamed formal publication",
                journal_id=None,
                container_title="Confirmed Journal",
                work_type="journal-article",
                issued_date="2016-01-01",
                published_date="2016-01-01",
                published_online_date=None,
                published_print_date=None,
                volume=None,
                issue=None,
                pages=None,
                article_number=None,
                official_url="https://doi.org/10.1000/preprint-target",
                record_kind="journal_article",
                first_seen_at=now,
                last_verified_at=now,
                updated_at=now,
            )
            conflicting_doi_target = Paper(
                doi="10.1000/not-an-article",
                title="Unrelated DOI record",
                normalized_title="unrelated doi record",
                journal_id=None,
                container_title=None,
                work_type=None,
                issued_date=None,
                published_date=None,
                published_online_date=None,
                published_print_date=None,
                volume=None,
                issue=None,
                pages=None,
                article_number=None,
                official_url="https://doi.org/10.1000/not-an-article",
                record_kind="unknown",
                first_seen_at=now,
                last_verified_at=now,
                updated_at=now,
            )
            db.add_all([candidate_target, confirmed_target, conflicting_doi_target])
            await db.flush()
            db.add(
                PaperAuthor(
                    paper_id=candidate_target.id,
                    author_order=0,
                    source_platform="crossref",
                    given_name="Ada",
                    family_name="Lovelace",
                    display_name="Ada Lovelace",
                    orcid=None,
                    affiliation=None,
                )
            )
            no_doi_raw = _raw_preprint()
            no_doi_raw.metadata["related_doi"] = None
            preprint_id = await upsert_arxiv_paper(
                db,
                paper=normalize_arxiv_paper(no_doi_raw, watched_category_code="cs.AI"),
                settings=settings,
            )
            assert await recompute_publication_relations(db, paper_id=preprint_id) == 1
            await db.flush()
            relation = await db.scalar(select(PaperRelation))
            assert relation is not None
            assert relation.status == "candidate"
            assert relation.to_paper_id == candidate_target.id

            await merge_papers(
                db,
                survivor_id=confirmed_target.id,
                loser_id=candidate_target.id,
            )
            await db.flush()
            relation = await db.scalar(select(PaperRelation))
            assert relation is not None
            assert relation.status == "candidate"
            assert relation.to_paper_id == confirmed_target.id

            source = await db.scalar(
                select(PaperSourceRecord).where(PaperSourceRecord.paper_id == preprint_id)
            )
            assert source is not None
            source.raw_metadata = {**source.raw_metadata, "related_doi": conflicting_doi_target.doi}
            assert await recompute_publication_relations(db, paper_id=preprint_id) == 0
            assert await db.scalar(select(PaperRelation)) is None

            source.raw_metadata = {**source.raw_metadata, "related_doi": confirmed_target.doi}
            assert await recompute_publication_relations(db, paper_id=preprint_id) == 1
            assert await recompute_publication_relations(db, paper_id=preprint_id) == 1
            await db.commit()

        async with session_factory() as db:
            relations = list((await db.scalars(select(PaperRelation))).all())
            assert len(relations) == 1
            assert relations[0].status == "confirmed"
            assert relations[0].from_paper_id == preprint_id
            assert relations[0].to_paper_id == confirmed_target.id
            preprint = await db.get(Paper, preprint_id)
            assert preprint is not None and preprint.doi is None
    finally:
        await engine.dispose()


async def test_concurrent_arxiv_ingestion_converges_on_one_preprint() -> None:
    settings = Settings()
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    normalized = normalize_arxiv_paper(_raw_preprint(), watched_category_code="cs.AI")

    async def ingest_once() -> int:
        async with session_factory() as db:
            paper_id = await upsert_arxiv_paper(db, paper=normalized, settings=settings)
            await db.commit()
            return paper_id

    try:
        first_id, second_id = await asyncio.gather(ingest_once(), ingest_once())
        assert first_id == second_id
        async with session_factory() as db:
            assert await db.scalar(select(func.count()).select_from(Paper)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperVersion)) == 2
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(PaperIdentifier)
                    .where(PaperIdentifier.scheme == "arxiv")
                )
                == 1
            )
    finally:
        await engine.dispose()


async def test_arxiv_source_poll_commits_rows_and_checkpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        arxiv_live_enabled=True,
        arxiv_max_windows_per_task=1,
        arxiv_max_pages_per_task=2,
        arxiv_initial_lookback_days=1,
    )
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    requests: list[dict[str, object]] = []

    class FakeArxivClient:
        def __init__(self, *_: object, **__: object) -> None:
            pass

        async def __aenter__(self) -> "FakeArxivClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def list_records_page(self, **kwargs: object) -> SourcePage:
            requests.append(kwargs)
            return SourcePage(
                items=(_raw_preprint(),),
                failures=(),
                next_cursor=None,
                item_count=1,
                retrieved_at=datetime.now(UTC),
            )

    monkeypatch.setattr(source_tasks, "ArxivClient", FakeArxivClient)
    monkeypatch.setattr(source_tasks, "get_settings", lambda: settings)
    monkeypatch.setattr(source_tasks, "_dispatch_paper_matches", lambda _: None)
    try:
        async with session_factory() as db:
            categories = resolve_arxiv_categories(["cs.AI"])
            watches, _ = await ensure_arxiv_category_watches(
                db,
                categories=categories,
                settings=settings,
                preview_lease=True,
            )
            await db.commit()
            watch_id = watches["cs.AI"]
        first = await source_tasks._poll_source(watch_id)
        second = await source_tasks._poll_source(watch_id)
        assert first["status"] == second["status"] == "completed"
        assert requests
        assert all(request["set_spec"] == "cs:cs:AI" for request in requests)
        assert all("category_code" not in request for request in requests)
        assert all(request["resumption_token"] is None for request in requests)
        async with session_factory() as db:
            assert await db.scalar(select(func.count()).select_from(Paper)) == 1
            assert await db.scalar(select(func.count()).select_from(PaperVersion)) == 2
            checkpoint = await db.get(SourceCheckpoint, watch_id)
            assert checkpoint is not None
            assert checkpoint.high_water_oai_date is not None
            assert checkpoint.pending_oai_end_date is None
    finally:
        await engine.dispose()


async def test_arxiv_set_spec_failure_stops_before_transport_and_checkpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(arxiv_live_enabled=True)
    await _reset(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    client_creations = 0

    class UnexpectedArxivClient:
        def __init__(self, *_: object, **__: object) -> None:
            nonlocal client_creations
            client_creations += 1

    def fail_mapping(_: object) -> str:
        raise RuntimeError("fixture SetSpec failure")

    monkeypatch.setattr(source_tasks, "ArxivClient", UnexpectedArxivClient)
    monkeypatch.setattr(source_tasks, "arxiv_oai_set_spec", fail_mapping)
    monkeypatch.setattr(source_tasks, "get_settings", lambda: settings)
    try:
        async with session_factory() as db:
            watches, _ = await ensure_arxiv_category_watches(
                db,
                categories=resolve_arxiv_categories(["cs.AI"]),
                settings=settings,
                preview_lease=True,
            )
            await db.commit()
            watch_id = watches["cs.AI"]
        result = await source_tasks._poll_source(watch_id)
        assert result == {
            "status": "disabled",
            "watch_id": watch_id,
            "code": "arxiv_category_catalog_drift",
        }
        assert client_creations == 0
        async with session_factory() as db:
            watch = await db.get(SourceWatch, watch_id)
            checkpoint = await db.get(SourceCheckpoint, watch_id)
            assert watch is not None and watch.enabled is False
            assert checkpoint is not None
            assert checkpoint.last_attempt_at is None
            assert checkpoint.pending_oai_end_date is None
            assert checkpoint.last_error_code == "arxiv_category_catalog_drift"
    finally:
        await engine.dispose()


async def test_disabled_live_preprint_preview_is_terminal_without_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(arxiv_live_enabled=False)
    await _reset(settings)
    sent_tasks: list[tuple[str, list[object] | None]] = []
    monkeypatch.setattr(
        celery_app,
        "send_task",
        lambda name, args=None, **_: sent_tasks.append((name, args)),
    )
    engine = create_database_engine(settings.database_url)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        async with create_session_factory(engine)() as db:
            result = await preview_preprint_subscription(
                db,
                redis,
                category_codes=["cs.HC"],
                include_keywords=["brain-computer interface"],
                exclude_keywords=[],
                daily_item_limit=20,
                settings=settings,
                match_mode="focused",
            )
            assert result.sync_state == "failed"
            assert result.retry_after_seconds is None
            assert result.source_states[0].code == "arxiv_configuration"
            watch = await db.scalar(select(SourceWatch))
            assert watch is not None
            assert watch.enabled is False
        assert sent_tasks == []
    finally:
        await redis.aclose()
        await engine.dispose()


async def test_preprint_preview_create_csrf_shared_watch_and_ownership(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(arxiv_live_enabled=True)
    await _reset(settings)
    sent_tasks: list[tuple[str, list[object] | None]] = []
    monkeypatch.setattr(
        celery_app,
        "send_task",
        lambda name, args=None, **_: sent_tasks.append((name, args)),
    )
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with (
            AsyncClient(transport=transport, base_url="http://api") as first,
            AsyncClient(transport=transport, base_url="http://api") as second,
        ):

            async def register_and_login(client: AsyncClient, email: str) -> str:
                password = "A sufficiently long phase three phrase 42!"  # noqa: S105
                csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
                assert (
                    await client.post(
                        "/api/v1/auth/register",
                        json={"email": email, "password": password},
                        headers={"x-csrf-token": csrf},
                    )
                ).status_code == 202
                csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
                login = await client.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": password},
                    headers={"x-csrf-token": csrf},
                )
                assert login.status_code == 200
                return str(login.json()["csrf_token"])

            assert (
                await first.post(
                    "/api/v1/catalog/arxiv-topic-suggestions",
                    json={"query": "BCI", "limit": 10},
                )
            ).status_code == 401
            first_csrf = await register_and_login(first, "phase03-first@example.com")
            await register_and_login(second, "phase03-second@example.com")
            suggestions = await first.post(
                "/api/v1/catalog/arxiv-topic-suggestions",
                json={"query": "BCI", "limit": 10},
            )
            assert suggestions.status_code == 200
            assert suggestions.headers["cache-control"] == "no-store"
            suggestion_body = suggestions.json()
            assert suggestion_body["items"][0]["topic_id"] == "brain-computer-interface"
            assert "query" not in suggestion_body
            assert {item["code"] for item in suggestion_body["items"][0]["categories"]} == {
                "cs.HC",
                "eess.SP",
                "q-bio.NC",
                "cs.LG",
            }

            body = {
                "category_codes": ["cs.AI"],
                "match_mode": "broad",
                "include_keywords": [],
                "exclude_keywords": [],
                "timezone": "UTC",
                "daily_item_limit": 20,
            }
            assert (
                await first.post("/api/v1/subscriptions/preprints/preview", json=body)
            ).status_code == 403
            preview = await first.post(
                "/api/v1/subscriptions/preprints/preview",
                json=body,
                headers={"x-csrf-token": first_csrf},
            )
            assert preview.status_code == 200
            assert preview.json()["sync_state"] == "syncing"
            assert (
                await first.post(
                    "/api/v1/subscriptions/preprints",
                    json={**body, "name": "AI preprints"},
                )
            ).status_code == 403
            invalid = await first.post(
                "/api/v1/subscriptions/preprints/preview",
                json={**body, "category_codes": ["unknown.XY"]},
                headers={"x-csrf-token": first_csrf},
            )
            assert invalid.status_code == 422
            focused_without_labels = await first.post(
                "/api/v1/subscriptions/preprints/preview",
                json={**body, "match_mode": "focused"},
                headers={"x-csrf-token": first_csrf},
            )
            assert focused_without_labels.status_code == 422
            created = await first.post(
                "/api/v1/subscriptions/preprints",
                json={**body, "name": "AI preprints"},
                headers={"x-csrf-token": first_csrf},
            )
            assert created.status_code == 201
            assert created.json()["subscription_type"] == "preprint"
            assert created.json()["match_mode"] == "broad"
            assert created.json()["journal_id"] is None
            subscription_id = created.json()["id"]
            updated = await first.patch(
                f"/api/v1/subscriptions/{subscription_id}",
                json={"match_mode": "focused", "include_keywords": ["brain-computer interface"]},
                headers={"x-csrf-token": first_csrf},
            )
            assert updated.status_code == 200
            assert updated.json()["match_mode"] == "focused"
            assert updated.json()["filter_version"] == 2
            assert (await second.get(f"/api/v1/subscriptions/{subscription_id}")).status_code == 404
            assert {name for name, _ in sent_tasks} >= {"source.poll", "subscription.match"}

    engine = create_database_engine(settings.database_url)
    try:
        async with create_session_factory(engine)() as db:
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(SourceWatch)
                    .where(SourceWatch.condition_key == "category:cs.AI")
                )
                == 1
            )
            orphan_watches, _ = await ensure_arxiv_category_watches(
                db,
                categories=resolve_arxiv_categories(["cs.LG"]),
                settings=settings,
                preview_lease=True,
            )
            await db.commit()
            orphan = await db.get(SourceWatch, orphan_watches["cs.LG"])
            assert orphan is not None
            orphan.preview_lease_until = utc_now() - timedelta(seconds=1)
            await db.commit()
            await claim_due_watch_ids(db)
            await db.refresh(orphan)
            assert orphan.enabled is False
    finally:
        await engine.dispose()
