import uuid
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import text

from app.adapters.arxiv import ArxivClient, ArxivRetryableError
from app.adapters.crossref import CrossrefClient, CrossrefRetryableError
from app.adapters.openalex import OpenAlexClient, OpenAlexRetryableError
from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.core.metrics import read_metric_counters
from app.models.journal import Journal, JournalISSN
from app.models.paper_identity import JournalSourceIdentifier
from app.models.source_watch import SourceCheckpoint, SourceWatch
from app.models.subscription import Subscription
from app.models.user import User
from app.tasks import source as source_tasks

pytestmark = pytest.mark.integration

Handler = Callable[[httpx.Request], Coroutine[None, None, httpx.Response]]


async def _reset(settings: Settings) -> None:
    engine = create_database_engine(settings.database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "TRUNCATE recovery_requests, source_run_failures, admin_commands, audit_logs, "
                    "correction_requests, paper_relations, feed_items, daily_feeds, "
                    "subscription_matches, subscription_taxonomy_filters, subscription_filters, "
                    "paper_topics, paper_versions, taxonomy_nodes, paper_id_aliases, "
                    "paper_identifiers, journal_source_identifiers, task_failures, paper_keywords, "
                    "paper_authors, paper_source_records, papers, source_checkpoints, "
                    "subscription_watches, source_watches, subscription_journals, "
                    "subscription_sources, subscriptions, journal_issns, journals, user_sessions, "
                    "users RESTART IDENTITY CASCADE"
                )
            )
    finally:
        await engine.dispose()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis.flushdb()
    finally:
        await redis.aclose()


async def _seed_watches(settings: Settings) -> dict[str, tuple[int, object]]:
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    now = datetime.now(UTC).replace(microsecond=0)
    try:
        async with session_factory() as db:
            user = User(
                id=uuid.uuid4(),
                email="phase04d-source-fixture@example.test",
                password_hash=f"unused-{uuid.uuid4()}",
            )
            journal = Journal(
                display_name="Phase 04D Fixture Journal",
                publisher="Fixture",
                canonical_issn="2049-3630",
            )
            db.add_all([user, journal])
            await db.flush()
            db.add(JournalISSN(issn="2049-3630", journal_id=journal.id, media_type="electronic"))
            db.add(
                JournalSourceIdentifier(
                    journal_id=journal.id,
                    source_platform="openalex",
                    source_id="S4210214273",
                )
            )
            db.add(
                Subscription(
                    user_id=user.id,
                    name="Phase 04D fixture",
                    subscription_type="journal",
                    configuration_status="ready",
                )
            )
            watches = {
                "crossref": SourceWatch(
                    source_platform="crossref",
                    watch_type="journal",
                    condition_key="journal:phase04d-crossref",
                    journal_id=journal.id,
                    enabled=True,
                    next_run_at=now,
                    poll_interval_seconds=3600,
                ),
                "openalex": SourceWatch(
                    source_platform="openalex",
                    watch_type="journal",
                    condition_key="journal:phase04d-openalex",
                    journal_id=journal.id,
                    enabled=True,
                    next_run_at=now,
                    poll_interval_seconds=10800,
                ),
                "arxiv": SourceWatch(
                    source_platform="arxiv",
                    watch_type="category",
                    condition_key="category:cs.DC",
                    journal_id=None,
                    enabled=True,
                    next_run_at=now,
                    poll_interval_seconds=86400,
                ),
            }
            db.add_all(watches.values())
            await db.flush()
            crossref_high_water = now - timedelta(days=2)
            openalex_high_water = now.date() - timedelta(days=2)
            arxiv_high_water = now.date() - timedelta(days=2)
            db.add_all(
                [
                    SourceCheckpoint(
                        source_watch_id=watches["crossref"].id,
                        high_water_updated_at=crossref_high_water,
                    ),
                    SourceCheckpoint(
                        source_watch_id=watches["openalex"].id,
                        high_water_publication_date=openalex_high_water,
                        bootstrap_complete=True,
                        last_rescan_at=now,
                    ),
                    SourceCheckpoint(
                        source_watch_id=watches["arxiv"].id,
                        high_water_oai_date=arxiv_high_water,
                    ),
                ]
            )
            await db.commit()
            return {
                "crossref": (watches["crossref"].id, crossref_high_water),
                "openalex": (watches["openalex"].id, openalex_high_water),
                "arxiv": (watches["arxiv"].id, arxiv_high_water),
            }
    finally:
        await engine.dispose()


def _settings() -> Settings:
    return Settings(
        crossref_base_url="https://phase04d-crossref.invalid",
        crossref_contact_email="fixture@example.com",
        openalex_base_url="https://phase04d-openalex.invalid",
        openalex_api_key="fixture-key",
        arxiv_oai_base_url="https://phase04d-arxiv.invalid/oai",
        arxiv_live_enabled=True,
        arxiv_request_interval_seconds=3,
        source_circuit_error_threshold=5,
        source_global_failure_threshold=10,
    )


def _handler(failure: str, calls: list[str]) -> Handler:
    async def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host or "")
        if failure == "timeout":
            raise httpx.ReadTimeout("fixture timeout", request=request)
        headers = {"retry-after": "7"} if failure == "429" else {}
        return httpx.Response(int(failure), headers=headers, json={"error": "fixture"})

    return handle


@pytest.mark.parametrize(
    ("source", "failure", "error_type", "metric_class"),
    [
        ("crossref", "429", CrossrefRetryableError, "rate_limited"),
        ("crossref", "503", CrossrefRetryableError, "network"),
        ("crossref", "timeout", CrossrefRetryableError, "timeout"),
        ("openalex", "429", OpenAlexRetryableError, "quota"),
        ("openalex", "503", OpenAlexRetryableError, "network"),
        ("openalex", "timeout", OpenAlexRetryableError, "timeout"),
        ("arxiv", "429", ArxivRetryableError, "rate_limited"),
        ("arxiv", "503", ArxivRetryableError, "network"),
        ("arxiv", "timeout", ArxivRetryableError, "timeout"),
    ],
)
async def test_fixture_source_faults_preserve_high_water_and_source_isolation(
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    failure: str,
    error_type: type[Exception],
    metric_class: str,
) -> None:
    settings = _settings()
    assert settings.database_url.rsplit("/", 1)[-1] == "paper_daily_test"
    assert settings.redis_url.endswith("/3")
    await _reset(settings)
    seeded = await _seed_watches(settings)
    watch_id, original_high_water = seeded[source]
    calls: list[str] = []
    http = httpx.AsyncClient(
        base_url={
            "crossref": settings.crossref_base_url,
            "openalex": settings.openalex_base_url,
            "arxiv": settings.arxiv_oai_base_url,
        }[source],
        transport=httpx.MockTransport(_handler(failure, calls)),
    )

    if source == "crossref":
        monkeypatch.setattr(
            source_tasks,
            "CrossrefClient",
            lambda current, redis: CrossrefClient(current, redis, http_client=http),
        )
    elif source == "openalex":
        monkeypatch.setattr(
            source_tasks,
            "OpenAlexClient",
            lambda current, redis: OpenAlexClient(current, redis, http_client=http),
        )
    else:
        monkeypatch.setattr(
            source_tasks,
            "ArxivClient",
            lambda current, redis: ArxivClient(current, redis, http_client=http),
        )
    monkeypatch.setattr(source_tasks, "get_settings", lambda: settings)
    try:
        with pytest.raises(error_type):
            await source_tasks._poll_source(watch_id)
    finally:
        await http.aclose()

    expected_host = {
        "crossref": "phase04d-crossref.invalid",
        "openalex": "phase04d-openalex.invalid",
        "arxiv": "phase04d-arxiv.invalid",
    }[source]
    assert calls == [expected_host]

    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            for candidate, (candidate_id, candidate_high_water) in seeded.items():
                watch = await db.get(SourceWatch, candidate_id)
                checkpoint = await db.get(SourceCheckpoint, candidate_id)
                assert watch is not None and checkpoint is not None
                assert watch.enabled is True
                if candidate == source:
                    assert checkpoint.consecutive_errors == 1
                    assert checkpoint.last_error_code == f"{source}_retryable"
                else:
                    assert checkpoint.consecutive_errors == 0
                    assert checkpoint.last_error_code is None
                if candidate == "crossref":
                    assert checkpoint.high_water_updated_at == candidate_high_water
                    assert (checkpoint.pending_window_end is not None) is (candidate == source)
                elif candidate == "openalex":
                    assert checkpoint.high_water_publication_date == candidate_high_water
                    assert (checkpoint.pending_publication_start is not None) is (
                        candidate == source
                    )
                else:
                    assert checkpoint.high_water_oai_date == candidate_high_water
                    assert (checkpoint.pending_oai_end_date is not None) is (candidate == source)
    finally:
        await engine.dispose()

    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        counters = await read_metric_counters(redis)
    finally:
        await redis.aclose()
    assert counters["source_poll"] == {f"{source}|retry": 1}
    assert counters["source_retry"] == {f"{source}|{metric_class}": 1}
