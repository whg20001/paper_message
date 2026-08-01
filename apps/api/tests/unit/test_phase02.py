import time
from datetime import UTC, datetime
from typing import Any, cast

import httpx
import pytest
from redis.asyncio import Redis

from app.adapters.openalex import (
    OpenAlexClient,
    OpenAlexConfigurationError,
    OpenAlexError,
    OpenAlexPlanError,
    OpenAlexRetryableError,
    _quota_retry_after,
    sanitize_topic,
    sanitize_work,
)
from app.core.config import Settings
from app.services.dates import local_feed_date
from app.services.enrichment import normalize_openalex_paper
from app.services.matching import (
    MatchFilterSpec,
    PaperMatchInput,
    match_paper,
    normalize_match_text,
)


class _FakeLock:
    async def acquire(self) -> bool:
        return True

    async def owned(self) -> bool:
        return True

    async def release(self) -> None:
        return None


class _FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def lock(self, *_: object, **__: object) -> _FakeLock:
        return _FakeLock()

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def set(self, key: str, value: str, **_: object) -> bool:
        self.values[key] = value
        return True


def _redis() -> Redis:
    return cast(Redis, cast(Any, _FakeRedis()))


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "database_url": "postgresql+psycopg://test:test@localhost/test",
        "redis_url": "redis://localhost:6379/2",
        "celery_broker_url": "memory://",
        "celery_result_backend": "cache+memory://",
        "openalex_api_key": "fixture-key",
        "openalex_base_url": "https://openalex.stub.invalid",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_openalex_sanitizer_removes_forbidden_nested_fields() -> None:
    raw = sanitize_work(
        {
            "id": "https://openalex.org/W123",
            "doi": None,
            "title": "Allowed title",
            "publication_date": "2026-08-01",
            "abstract_inverted_index": {"secret": [0]},
            "locations": [{"pdf_url": "https://example.invalid/file.pdf"}],
            "authorships": [
                {
                    "author_position": "first",
                    "raw_author_name": "drop",
                    "raw_affiliation_strings": ["drop"],
                    "author": {
                        "id": "https://openalex.org/A1",
                        "display_name": "Ada Lovelace",
                        "orcid": "https://orcid.org/0000-0000-0000-0001",
                    },
                    "institutions": [
                        {
                            "display_name": "Public University",
                            "ror": "https://ror.org/private-shape",
                        }
                    ],
                }
            ],
            "topics": [
                {
                    "id": "https://openalex.org/T1",
                    "display_name": "Machine Learning",
                    "score": 0.9,
                    "domain": {
                        "id": "https://openalex.org/domains/3",
                        "display_name": "Physical Sciences",
                    },
                    "field": {
                        "id": "https://openalex.org/fields/17",
                        "display_name": "Computer Science",
                    },
                    "subfield": {
                        "id": "https://openalex.org/subfields/1702",
                        "display_name": "Artificial Intelligence",
                    },
                }
            ],
            "keywords": [{"id": "k1", "display_name": "AI", "score": 0.8}],
        }
    )
    serialized = str(raw.metadata).casefold()
    assert raw.source_record_id == "W123"
    assert "abstract" not in serialized
    assert "location" not in serialized
    assert "pdf" not in serialized
    assert "raw_author" not in serialized
    assert "raw_affiliation" not in serialized
    assert "ror" not in serialized
    paper = normalize_openalex_paper(raw)
    assert paper.doi is None
    assert paper.authors[0].display_name == "Ada Lovelace"
    assert paper.keywords == ("AI",)
    assert paper.topics[0].topic["source_id"] == "T1"


async def test_openalex_page_uses_verified_free_tier_parameters() -> None:
    seen: dict[str, str | None] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        for key in ("filter", "sort", "per_page", "cursor", "select", "api_key"):
            seen[key] = request.url.params.get(key)
        return httpx.Response(
            200,
            json={
                "meta": {"next_cursor": "next"},
                "results": [
                    {
                        "id": "https://openalex.org/W123",
                        "doi": "https://doi.org/10.1000/example",
                        "title": "Example",
                        "publication_date": "2026-08-01",
                        "authorships": [],
                        "topics": [],
                        "keywords": [],
                    }
                ],
            },
        )

    http = httpx.AsyncClient(
        base_url="https://openalex.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = OpenAlexClient(_settings(), _redis(), http_client=http)
    try:
        page = await client.get_works_page(
            source_id="S4210214273",
            cursor="*",
            from_publication_date=datetime(2026, 7, 25, tzinfo=UTC).date(),
            to_publication_date=datetime(2026, 8, 1, tzinfo=UTC).date(),
        )
    finally:
        await http.aclose()
    assert seen["filter"] == (
        "primary_location.source.id:S4210214273,"
        "from_publication_date:2026-07-25,to_publication_date:2026-08-01"
    )
    assert seen["sort"] == "publication_date:desc"
    assert seen["per_page"] == "100"
    assert seen["cursor"] == "*"
    assert "abstract" not in (seen["select"] or "")
    assert seen["api_key"] == "fixture-key"
    assert page.items[0].source_record_id == "W123"
    assert page.next_cursor == "next"


async def test_openalex_requires_a_key_before_any_request() -> None:
    requested = False

    async def handler(_: httpx.Request) -> httpx.Response:
        nonlocal requested
        requested = True
        return httpx.Response(200, json={"results": []})

    http = httpx.AsyncClient(
        base_url="https://openalex.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = OpenAlexClient(_settings(openalex_api_key=None), _redis(), http_client=http)
    try:
        with pytest.raises(OpenAlexConfigurationError):
            await client.search_topics("machine learning", limit=5)
    finally:
        await http.aclose()
    assert requested is False


@pytest.mark.parametrize(
    ("status_code", "payload", "error_type", "retryable"),
    [
        (401, {"error": "invalid key"}, OpenAlexConfigurationError, False),
        (500, {"error": "server"}, OpenAlexRetryableError, True),
    ],
)
async def test_openalex_error_matrix(
    status_code: int,
    payload: dict[str, str],
    error_type: type[OpenAlexError],
    retryable: bool,
) -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=payload)

    http = httpx.AsyncClient(
        base_url="https://openalex.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = OpenAlexClient(_settings(), _redis(), http_client=http)
    try:
        with pytest.raises(error_type) as failure:
            await client.search_topics("machine learning", limit=5)
        assert failure.value.retryable is retryable
    finally:
        await http.aclose()


async def test_openalex_plan_429_is_not_retryable() -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "Plan upgrade required"})

    http = httpx.AsyncClient(
        base_url="https://openalex.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = OpenAlexClient(_settings(), _redis(), http_client=http)
    try:
        with pytest.raises(OpenAlexPlanError) as failure:
            await client.search_topics("machine learning", limit=5)
        assert failure.value.retryable is False
    finally:
        await http.aclose()


async def test_openalex_follows_one_same_host_merge_without_leaking_key() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(
                301,
                headers={"location": "https://openalex.stub.invalid/sources/S4210214273"},
            )
        return httpx.Response(
            200,
            json={
                "id": "https://openalex.org/S4210214273",
                "display_name": "Journal of Open Source Software",
                "issn_l": "2475-9066",
                "issn": ["2475-9066"],
                "type": "journal",
            },
        )

    http = httpx.AsyncClient(
        base_url="https://openalex.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = OpenAlexClient(_settings(), _redis(), http_client=http)
    try:
        source = await client.get_source_by_issn("2475-9066")
    finally:
        await http.aclose()
    assert source.source_id == "S4210214273"
    assert len(requests) == 2
    assert all(request.url.params.get("api_key") == "fixture-key" for request in requests)
    assert "fixture-key" not in repr(_settings())


async def test_openalex_rejects_merged_redirect_to_unapproved_port() -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            301,
            headers={"location": "https://openalex.stub.invalid:8443/sources/S1"},
        )

    http = httpx.AsyncClient(
        base_url="https://openalex.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = OpenAlexClient(_settings(), _redis(), http_client=http)
    try:
        with pytest.raises(OpenAlexError, match="unapproved host"):
            await client.get_source_by_issn("2475-9066")
    finally:
        await http.aclose()


def test_openalex_quota_reset_epoch_is_converted_to_bounded_delay() -> None:
    delay = _quota_retry_after(httpx.Headers({"x-ratelimit-reset": str(time.time() + 90)}))
    assert delay is not None
    assert 85 <= delay <= 90
    assert _quota_retry_after(httpx.Headers({"retry-after": "999999"})) == 86400


def test_openalex_normalization_caps_authors_and_rejects_missing_title() -> None:
    authors = [
        {
            "author": {
                "id": f"https://openalex.org/A{index + 1}",
                "display_name": f"Author {index + 1}",
                "orcid": None,
            },
            "institutions": [],
        }
        for index in range(105)
    ]
    raw = sanitize_work(
        {
            "id": "https://openalex.org/W999",
            "title": "Large collaboration",
            "publication_date": "2026-08-01",
            "authorships": authors,
            "topics": [
                {
                    "id": "https://openalex.org/T1",
                    "display_name": "Incomplete topic",
                }
            ],
            "keywords": [],
        }
    )
    normalized = normalize_openalex_paper(raw)
    assert len(normalized.authors) == 100
    assert normalized.topics == ()
    with pytest.raises(ValueError, match="no usable title"):
        normalize_openalex_paper(
            sanitize_work(
                {
                    "id": "https://openalex.org/W1000",
                    "authorships": [],
                    "topics": [],
                    "keywords": [],
                }
            )
        )


def test_topic_sanitizer_builds_four_level_path() -> None:
    topic = sanitize_topic(
        {
            "id": "https://openalex.org/T1",
            "display_name": "Machine Learning",
            "domain": {
                "id": "https://openalex.org/domains/3",
                "display_name": "Physical Sciences",
            },
            "field": {
                "id": "https://openalex.org/fields/17",
                "display_name": "Computer Science",
            },
            "subfield": {
                "id": "https://openalex.org/subfields/1702",
                "display_name": "Artificial Intelligence",
            },
        }
    )
    assert topic.domain["source_id"] == "domains/3"
    assert topic.topic["source_id"] == "T1"


def test_matcher_normalization_boundaries_exclusion_and_taxonomy() -> None:
    assert normalize_match_text("ＡＩ   Research") == "ai research"
    paper = PaperMatchInput(
        title="AI methods for 机器学习",
        keywords=("Machine Learning",),
        topic_ancestor_ids=((101, 100, 99, 98),),
    )
    result = match_paper(
        MatchFilterSpec(
            include_keywords=("AI", "Machine Learning", "机器学习"),
            exclude_keywords=(),
            taxonomy_node_ids=(100, 98),
        ),
        paper,
    )
    assert result is not None
    assert result.score == 14
    assert (
        match_paper(
            MatchFilterSpec(
                include_keywords=("AI",),
                exclude_keywords=("机器学习",),
                taxonomy_node_ids=(100,),
            ),
            paper,
        )
        is None
    )
    assert (
        match_paper(
            MatchFilterSpec(include_keywords=("AI",), exclude_keywords=(), taxonomy_node_ids=()),
            PaperMatchInput(title="Said methods", keywords=(), topic_ancestor_ids=()),
        )
        is None
    )


def test_local_feed_date_uses_iana_timezone_without_constructing_wall_time() -> None:
    autumn_fold = datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
    spring_boundary = datetime(2026, 3, 29, 0, 30, tzinfo=UTC)
    assert local_feed_date(autumn_fold, "UTC").isoformat() == "2026-11-01"
    assert local_feed_date(autumn_fold, "America/New_York").isoformat() == "2026-11-01"
    assert local_feed_date(autumn_fold, "Asia/Shanghai").isoformat() == "2026-11-01"
    assert local_feed_date(spring_boundary, "Europe/Berlin").isoformat() == "2026-03-29"
    with pytest.raises(ValueError, match="timezone-aware"):
        local_feed_date(datetime(2026, 8, 1), "UTC")
