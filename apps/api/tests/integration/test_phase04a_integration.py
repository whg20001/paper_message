import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import text

from app.adapters.crossref import CrossrefRetryableError
from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.core.metrics import record_http_request, record_source_poll, record_source_retry
from app.main import create_app
from app.models.journal import Journal
from app.models.source_watch import SourceCheckpoint, SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription
from app.models.user import User
from app.repositories.watches import (
    claim_due_watch_ids,
    get_watch_context,
    record_watch_error,
    recover_stale_source_watches,
)
from app.services.source_policy import (
    get_source_circuit_state,
    record_source_failure,
    record_source_success,
)
from app.tasks import source as source_tasks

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


async def _seed_resilience_watches(settings: Settings) -> tuple[int, int, int, datetime]:
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    now = datetime.now(UTC)
    high_water = now - timedelta(days=2)
    try:
        async with session_factory() as db:
            user = User(
                id=uuid.uuid4(),
                email="phase04a@example.test",
                password_hash=f"unused-{uuid.uuid4()}",
            )
            journal = Journal(
                display_name="Phase 04A Journal",
                publisher="Example",
                canonical_issn="2049-3630",
            )
            db.add_all([user, journal])
            await db.flush()
            subscription = Subscription(
                user_id=user.id,
                name="Phase 04A resilience",
                subscription_type="journal",
                configuration_status="ready",
            )
            db.add(subscription)
            await db.flush()
            future_pause = SourceWatch(
                watch_type="journal",
                source_platform="crossref",
                condition_key="journal:phase04a-future",
                journal_id=journal.id,
                enabled=True,
                paused_at=now,
                resume_at=now + timedelta(minutes=15),
                pause_reason_code="watch_error_threshold",
                next_run_at=now - timedelta(minutes=20),
                poll_interval_seconds=300,
            )
            expired_pause = SourceWatch(
                watch_type="journal",
                source_platform="crossref",
                condition_key="journal:phase04a-expired",
                journal_id=journal.id,
                enabled=True,
                paused_at=now - timedelta(minutes=20),
                resume_at=now - timedelta(minutes=5),
                pause_reason_code="watch_error_threshold",
                next_run_at=now - timedelta(minutes=20),
                poll_interval_seconds=300,
            )
            stale = SourceWatch(
                watch_type="journal",
                source_platform="openalex",
                condition_key="journal:phase04a-stale",
                journal_id=journal.id,
                enabled=True,
                next_run_at=now - timedelta(minutes=20),
                poll_interval_seconds=300,
            )
            db.add_all([future_pause, expired_pause, stale])
            await db.flush()
            for watch in (future_pause, expired_pause, stale):
                db.add_all(
                    [
                        SubscriptionWatch(
                            subscription_id=subscription.id,
                            source_watch_id=watch.id,
                        ),
                        SourceCheckpoint(
                            source_watch_id=watch.id,
                            high_water_updated_at=high_water,
                        ),
                    ]
                )
            await db.commit()
            return future_pause.id, expired_pause.id, stale.id, high_water
    finally:
        await engine.dispose()


async def test_watch_circuit_pause_claim_and_recovery_preserve_checkpoint_truth() -> None:
    settings = Settings()
    await _reset(settings)
    future_id, expired_id, stale_id, high_water = await _seed_resilience_watches(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            claimed = await claim_due_watch_ids(db)
            assert set(claimed) == {expired_id, stale_id}
            assert future_id not in claimed

            expired_context = await get_watch_context(db, expired_id)
            assert expired_context is not None
            assert expired_context.watch.paused_at is None
            assert expired_context.watch.resume_at is None
            assert expired_context.checkpoint.last_recovered_at is not None
            assert expired_context.checkpoint.high_water_updated_at == high_water
            assert expired_context.watch.next_run_at > datetime.now(UTC) + timedelta(minutes=9)

            for attempt in range(settings.source_circuit_error_threshold):
                await record_watch_error(
                    db,
                    context=expired_context,
                    code="crossref_timeout",
                    message="Bounded retryable failure",
                    circuit_error_threshold=settings.source_circuit_error_threshold,
                    circuit_cooldown_seconds=settings.source_circuit_cooldown_seconds,
                )
                assert expired_context.checkpoint.consecutive_errors == attempt + 1
            paused_watch = await db.get(SourceWatch, expired_id)
            paused_checkpoint = await db.get(SourceCheckpoint, expired_id)
            assert paused_watch is not None and paused_watch.enabled is True
            assert paused_watch.paused_at is not None
            assert paused_watch.resume_at is not None
            assert paused_watch.pause_reason_code == "watch_error_threshold"
            assert paused_checkpoint is not None
            assert paused_checkpoint.high_water_updated_at == high_water

            stale_context = await get_watch_context(db, stale_id)
            assert stale_context is not None
            stale_context.watch.next_run_at = datetime.now(UTC) - timedelta(minutes=20)
            await db.commit()
            recovery = await recover_stale_source_watches(db, stale_after_seconds=600)
            assert recovery == {"resumed": 0, "rescheduled": 1}
            await db.refresh(stale_context.watch)
            await db.refresh(stale_context.checkpoint)
            assert stale_context.watch.next_run_at > datetime.now(UTC) - timedelta(seconds=10)
            assert stale_context.checkpoint.last_recovered_at is not None
            assert stale_context.checkpoint.high_water_updated_at == high_water
    finally:
        await engine.dispose()


async def test_retryable_faults_open_watch_circuit_without_additional_source_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        source_circuit_error_threshold=2,
        source_global_failure_threshold=2,
        source_global_failure_window_seconds=60,
        source_circuit_cooldown_seconds=60,
    )
    await _reset(settings)
    _, watch_id, _, high_water = await _seed_resilience_watches(settings)
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            await claim_due_watch_ids(db)
    finally:
        await engine.dispose()

    calls = 0

    class FailingCrossrefClient:
        def __init__(self, *_: object) -> None:
            pass

        async def __aenter__(self) -> "FailingCrossrefClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def get_works_page(self, **_: object) -> None:
            nonlocal calls
            calls += 1
            raise CrossrefRetryableError("Injected bounded timeout")

    monkeypatch.setattr(source_tasks, "CrossrefClient", FailingCrossrefClient)
    monkeypatch.setattr(source_tasks, "get_settings", lambda: settings)
    for _ in range(2):
        with pytest.raises(CrossrefRetryableError):
            await source_tasks._poll_source(watch_id)
    result = await source_tasks._poll_source(watch_id)

    assert result == {"status": "inactive", "watch_id": watch_id}
    assert calls == 2
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            watch = await db.get(SourceWatch, watch_id)
            checkpoint = await db.get(SourceCheckpoint, watch_id)
            assert watch is not None and watch.enabled is True
            assert watch.paused_at is not None
            assert watch.pause_reason_code == "source_global_circuit"
            assert checkpoint is not None
            assert checkpoint.consecutive_errors == 2
            assert checkpoint.high_water_updated_at == high_water
            assert checkpoint.pending_window_end is not None
    finally:
        await engine.dispose()


async def test_global_source_circuit_isolated_by_source() -> None:
    settings = Settings(
        source_global_failure_threshold=5,
        source_global_failure_window_seconds=60,
        source_circuit_cooldown_seconds=60,
    )
    await _reset(settings)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        opened = await asyncio.gather(
            *(record_source_failure(redis, source="crossref", settings=settings) for _ in range(10))
        )
        assert any(opened)
        assert (await get_source_circuit_state(redis, "crossref")).is_open is True
        assert (await get_source_circuit_state(redis, "openalex")).is_open is False
        await record_source_success(redis, source="openalex")
        assert (await get_source_circuit_state(redis, "crossref")).is_open is True
    finally:
        await redis.aclose()


async def test_internal_metrics_are_low_cardinality_and_privacy_safe() -> None:
    settings = Settings(metrics_enabled=True)
    await _reset(settings)
    await _seed_resilience_watches(settings)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await record_http_request(
            redis,
            method="GET",
            route="/api/v1/feeds/latest",
            status_code=200,
        )
        await record_source_poll(redis, source="crossref", outcome="completed")
        await record_source_retry(redis, source="arxiv", error_code="arxiv_timeout")
    finally:
        await redis.aclose()

    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            response = await client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "paper_daily_http_requests_total" in response.text
    assert "paper_daily_source_poll_total" in response.text
    assert "paper_daily_source_retry_total" in response.text
    assert "paper_daily_source_circuit_open" in response.text
    assert "paper_daily_source_watch_state" in response.text
    assert "paper_daily_task_failure_open_total" in response.text
    assert 'route="/api/v1/feeds/latest"' in response.text
    assert 'source="crossref",outcome="completed"' in response.text
    assert 'source="arxiv",error_class="timeout"' in response.text
    assert 'source="crossref",state="paused"' in response.text
    serialized = response.text.casefold()
    for forbidden in (
        "phase04a@example.test",
        "query=",
        "authorization",
        "cookie",
        "postgresql://",
        "redis://",
    ):
        assert forbidden not in serialized
