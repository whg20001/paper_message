import time
from datetime import UTC, date, datetime
from typing import Any, cast

import httpx
import pytest
from redis.asyncio import Redis

from app.adapters.arxiv import (
    ArxivClient,
    ArxivConfigurationError,
    ArxivProtocolError,
    ArxivRetryableError,
    parse_list_records,
)
from app.core.config import Settings
from app.services.arxiv_catalog import (
    CATALOG_VERSION,
    ArxivCategory,
    arxiv_oai_set_spec,
    load_arxiv_categories,
    resolve_arxiv_categories,
)
from app.services.arxiv_normalization import normalize_arxiv_id, normalize_arxiv_paper
from app.services.arxiv_topic_recommendations import (
    RECOMMENDATION_VERSION,
    load_topic_profiles,
    search_topic_suggestions,
)
from app.services.matching import (
    MatchFilterSpec,
    PaperMatchInput,
    TaxonomyMatchEvidence,
    match_paper,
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
        "arxiv_live_enabled": True,
        "arxiv_oai_base_url": "https://arxiv-oai.stub.invalid/oai",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def _oai_xml(*, cursor: str = "next-page", extra_category: str = "unknown.XY") -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <responseDate>2026-08-01T00:00:00Z</responseDate>
  <request verb="ListRecords">https://example.invalid/oai</request>
  <ListRecords>
    <record>
      <header>
        <identifier>oai:arXiv.org:1501.00001</identifier>
        <datestamp>2026-08-01</datestamp>
        <setSpec>cs</setSpec>
        <setSpec>cs:cs</setSpec>
        <setSpec>cs:cs:AI</setSpec>
      </header>
      <metadata>
        <arXivRaw xmlns="http://arxiv.org/OAI/arXivRaw/">
          <id>1501.00001</id>
          <submitter>FORBIDDEN-SUBMITTER</submitter>
          <title>Safe preprint title</title>
          <authors>Ada Lovelace and Grace Hopper</authors>
          <comments>FORBIDDEN-COMMENTS</comments>
          <journal-ref>FORBIDDEN-JOURNAL-REF</journal-ref>
          <doi>10.1000/example</doi>
          <categories>cs.AI {extra_category}</categories>
          <abstract>FORBIDDEN-ABSTRACT</abstract>
          <version version="v1"><date>Thu, 1 Jan 2015 00:00:00 GMT</date>
            <size>1mb</size><source_type>D</source_type></version>
          <version version="v2"><date>Fri, 2 Jan 2015 00:00:00 GMT</date>
            <size>2mb</size><source_type>D</source_type></version>
        </arXivRaw>
      </metadata>
    </record>
    <resumptionToken>{cursor}</resumptionToken>
  </ListRecords>
</OAI-PMH>""".encode()


def test_arxiv_catalog_and_identifier_truth_table() -> None:
    categories = load_arxiv_categories()
    assert CATALOG_VERSION == "arxiv-taxonomy-2026-07-30"
    assert len(categories) == 155
    assert normalize_arxiv_id("arXiv:1501.00001v3").base_id == "1501.00001"
    assert normalize_arxiv_id("https://arxiv.org/abs/0706.0001v2").version_number == 2
    assert normalize_arxiv_id("hep-th/9901001v2").base_id == "hep-th/9901001"
    assert normalize_arxiv_id("math/0309136").base_id == "math/0309136"
    for invalid in (
        "1501.0001",
        "0706.00001",
        "1500.00001v0",
        "https://attacker.invalid/abs/1501.00001",
        "https://arxiv.org/pdf/1501.00001.pdf",
    ):
        with pytest.raises(ValueError):
            normalize_arxiv_id(invalid)


@pytest.mark.parametrize(
    ("category_code", "expected"),
    [
        ("cs.DL", "cs:cs:DL"),
        ("cs.AI", "cs:cs:AI"),
        ("eess.SP", "eess:eess:SP"),
        ("q-bio.NC", "q-bio:q-bio:NC"),
        ("math.NA", "math:math:NA"),
        ("astro-ph.CO", "physics:astro-ph:CO"),
        ("cond-mat.mes-hall", "physics:cond-mat:mes-hall"),
        ("physics.atom-ph", "physics:physics:atom-ph"),
        ("hep-th", "physics:hep-th"),
        ("math-ph", "physics:math-ph"),
    ],
)
def test_arxiv_oai_set_spec_truth_table(category_code: str, expected: str) -> None:
    category = resolve_arxiv_categories([category_code])[0]
    assert arxiv_oai_set_spec(category) == expected


def test_arxiv_oai_set_specs_are_complete_unique_and_fail_closed() -> None:
    categories = load_arxiv_categories()
    set_specs = [arxiv_oai_set_spec(category) for category in categories]
    assert len(set_specs) == len(set(set_specs)) == 155
    assert sum("." in item.code and item.archive_code is None for item in categories) == 104
    assert sum("." in item.code and item.archive_code is not None for item in categories) == 42
    assert sum("." not in item.code for item in categories) == 9
    with pytest.raises(RuntimeError, match="archive is inconsistent"):
        arxiv_oai_set_spec(ArxivCategory("cs.AI", "AI", "cs", "Computer Science", "wrong", True))
    with pytest.raises(RuntimeError, match="archive-only category is inconsistent"):
        arxiv_oai_set_spec(
            ArxivCategory("hep-th", "High Energy Physics", "physics", "Physics", None, True)
        )
    with pytest.raises(RuntimeError, match="valid OAI SetSpec"):
        arxiv_oai_set_spec(ArxivCategory("cs.AI", "AI", "bad:group", "Bad", None, True))


def test_arxiv_xml_projection_drops_forbidden_fields_before_normalization() -> None:
    page = parse_list_records(_oai_xml())
    assert page.item_count == 1
    assert page.next_cursor == "next-page"
    raw = page.items[0]
    serialized = str(raw.metadata).casefold()
    for forbidden in (
        "abstract",
        "comments",
        "submitter",
        "journal-ref",
        "source_type",
        "size",
        "forbidden-",
    ):
        assert forbidden not in serialized
    paper = normalize_arxiv_paper(raw, watched_category_code="cs.AI")
    assert paper.arxiv_id == "1501.00001"
    assert paper.related_doi == "10.1000/example"
    assert paper.authors == ("Ada Lovelace", "Grace Hopper")
    assert [item.version_label for item in paper.revisions] == ["v1", "v2"]
    assert paper.unknown_category_codes == ("unknown.XY",)
    assert set(paper.raw_metadata) == {
        "id",
        "title",
        "authors",
        "categories",
        "versions",
        "related_doi",
        "source_status",
        "oai_datestamp",
    }


def test_arxiv_xml_projects_legacy_no_doi_and_tombstone_records() -> None:
    legacy = (
        _oai_xml(cursor="", extra_category="cs.LG")
        .replace(b"1501.00001", b"hep-th/9901001")
        .replace(b"<doi>10.1000/example</doi>", b"")
    )
    legacy_paper = normalize_arxiv_paper(
        parse_list_records(legacy).items[0], watched_category_code="cs.AI"
    )
    assert legacy_paper.arxiv_id == "hep-th/9901001"
    assert legacy_paper.related_doi is None

    tombstone = b"""<?xml version="1.0"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <responseDate>2026-08-01T00:00:00Z</responseDate>
  <request verb="ListRecords">https://example.invalid/oai</request>
  <ListRecords><record><header status="deleted">
    <identifier>oai:arXiv.org:0706.0001</identifier><datestamp>2026-08-01</datestamp>
    <setSpec>cs</setSpec><setSpec>cs:cs</setSpec>
    <setSpec>cs:cs:AI</setSpec></header></record></ListRecords>
</OAI-PMH>"""
    raw = parse_list_records(tombstone).items[0]
    normalized = normalize_arxiv_paper(raw, watched_category_code="cs.AI")
    assert normalized.arxiv_id == "0706.0001"
    assert normalized.source_status == "deleted"
    assert set(normalized.raw_metadata) == {"id", "source_status", "oai_datestamp"}


def test_arxiv_xml_rejects_dtd_schema_drift_and_gapped_versions() -> None:
    with pytest.raises(ArxivProtocolError):
        parse_list_records(b'<!DOCTYPE x [<!ENTITY leak SYSTEM "file:///etc/passwd">]><x/>')
    drifted = _oai_xml(cursor="").replace(
        b"<comments>FORBIDDEN-COMMENTS</comments>",
        b"<new-field>unexpected</new-field>",
    )
    with pytest.raises(ArxivProtocolError, match="unexpected element"):
        parse_list_records(drifted)
    gapped = _oai_xml(cursor="").replace(b'version="v2"', b'version="v3"')
    raw = parse_list_records(gapped).items[0]
    with pytest.raises(ValueError, match="not contiguous"):
        normalize_arxiv_paper(raw, watched_category_code="cs.AI")


async def test_arxiv_client_live_gate_fails_before_transport() -> None:
    requests = 0

    async def handler(_: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(200, content=_oai_xml(cursor=""))

    http = httpx.AsyncClient(
        base_url="https://arxiv-oai.stub.invalid/oai",
        transport=httpx.MockTransport(handler),
    )
    client = ArxivClient(_settings(arxiv_live_enabled=False), _redis(), http_client=http)
    try:
        with pytest.raises(ArxivConfigurationError, match="live requests are disabled"):
            await client.list_records_page(
                set_spec="cs:cs:AI",
                from_date=date(2026, 8, 1),
                until_date=date(2026, 8, 1),
            )
    finally:
        await http.aclose()
    assert requests == 0


async def test_arxiv_client_uses_exact_oai_parameters_token_shape_and_global_pacing() -> None:
    requests: list[httpx.Request] = []
    request_times: list[float] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        request_times.append(time.monotonic())
        return httpx.Response(200, content=_oai_xml(cursor=""))

    http = httpx.AsyncClient(
        base_url="https://arxiv-oai.stub.invalid/oai",
        transport=httpx.MockTransport(handler),
    )
    client = ArxivClient(_settings(), _redis(), http_client=http)
    try:
        page = await client.list_records_page(
            set_spec="cs:cs:AI",
            from_date=date(2026, 7, 31),
            until_date=date(2026, 8, 1),
        )
        await client.list_records_page(
            set_spec="ignored-on-token-page",
            from_date=date(2026, 7, 31),
            until_date=date(2026, 8, 1),
            resumption_token="opaque-token",  # noqa: S106
        )
    finally:
        await http.aclose()
    assert page.items[0].source_record_id == "1501.00001"
    assert requests[0].url.path == "/oai"
    assert dict(requests[0].url.params) == {
        "verb": "ListRecords",
        "metadataPrefix": "arXivRaw",
        "set": "cs:cs:AI",
        "from": "2026-07-31",
        "until": "2026-08-01",
    }
    assert dict(requests[1].url.params) == {
        "verb": "ListRecords",
        "resumptionToken": "opaque-token",
    }
    assert request_times[1] - request_times[0] >= 2.9


@pytest.mark.parametrize(
    ("status", "error_type"),
    [
        (302, ArxivProtocolError),
        (400, ArxivProtocolError),
        (401, ArxivConfigurationError),
        (403, ArxivConfigurationError),
        (429, ArxivRetryableError),
        (500, ArxivRetryableError),
    ],
)
async def test_arxiv_client_classifies_http_failures(
    status: int, error_type: type[Exception]
) -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, headers={"location": "https://attacker.invalid/oai"})

    http = httpx.AsyncClient(
        base_url="https://arxiv-oai.stub.invalid/oai",
        transport=httpx.MockTransport(handler),
        follow_redirects=False,
    )
    client = ArxivClient(_settings(), _redis(), http_client=http)
    try:
        with pytest.raises(error_type):
            await client.list_records_page(
                set_spec="cs:cs:AI",
                from_date=date(2026, 8, 1),
                until_date=date(2026, 8, 1),
            )
    finally:
        await http.aclose()


async def test_arxiv_client_classifies_timeout_and_protocol_xml_failures() -> None:
    async def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("fixture timeout", request=request)

    http = httpx.AsyncClient(
        base_url="https://arxiv-oai.stub.invalid/oai",
        transport=httpx.MockTransport(timeout),
    )
    client = ArxivClient(_settings(), _redis(), http_client=http)
    try:
        with pytest.raises(ArxivRetryableError, match="timed out"):
            await client.list_records_page(
                set_spec="cs:cs:AI",
                from_date=date(2026, 8, 1),
                until_date=date(2026, 8, 1),
            )
    finally:
        await http.aclose()

    with pytest.raises(ArxivRetryableError, match="malformed XML"):
        parse_list_records(b"<OAI-PMH")
    bad_token = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <responseDate>2026-08-01T00:00:00Z</responseDate>
      <request verb="ListRecords">https://example.invalid/oai</request>
      <error code="badResumptionToken">expired</error>
    </OAI-PMH>"""
    with pytest.raises(ArxivRetryableError, match="token expired"):
        parse_list_records(bad_token)


async def test_arxiv_client_bounds_body_and_retryable_service_failure() -> None:
    async def oversized(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 1_048_577)

    http = httpx.AsyncClient(
        base_url="https://arxiv-oai.stub.invalid/oai",
        transport=httpx.MockTransport(oversized),
    )
    client = ArxivClient(_settings(arxiv_response_max_bytes=1_048_576), _redis(), http_client=http)
    try:
        with pytest.raises(ArxivRetryableError, match="size limit"):
            await client.list_records_page(
                set_spec="cs:cs:AI",
                from_date=date(2026, 8, 1),
                until_date=date(2026, 8, 1),
            )
    finally:
        await http.aclose()

    async def unavailable(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, headers={"retry-after": "9"})

    retry_http = httpx.AsyncClient(
        base_url="https://arxiv-oai.stub.invalid/oai",
        transport=httpx.MockTransport(unavailable),
    )
    retry_client = ArxivClient(_settings(), _redis(), http_client=retry_http)
    try:
        with pytest.raises(ArxivRetryableError) as failure:
            await retry_client.list_records_page(
                set_spec="cs:cs:AI",
                from_date=date(2026, 8, 1),
                until_date=date(2026, 8, 1),
            )
        assert failure.value.retry_after == 9
    finally:
        await retry_http.aclose()


def test_arxiv_category_match_is_source_specific_and_deduplicated() -> None:
    evidence = TaxonomyMatchEvidence(
        ancestor_ids=(31, 30),
        source_platform="arxiv",
        source_id="cs.AI",
        display_name="Artificial Intelligence",
    )
    result = match_paper(
        MatchFilterSpec(
            include_keywords=(),
            exclude_keywords=(),
            taxonomy_node_ids=(31,),
        ),
        PaperMatchInput(
            title="Safe preprint",
            keywords=(),
            topic_ancestor_ids=(evidence.ancestor_ids, evidence.ancestor_ids),
            taxonomy_evidence=(evidence, evidence),
        ),
    )
    assert result is not None
    assert result.score == 3
    assert result.matched_rules == (
        {
            "rule": "arxiv_category",
            "taxonomy_node_id": 31,
            "category_code": "cs.AI",
            "category_name": "Artificial Intelligence",
            "score": 3,
        },
    )


def test_topic_recommendation_catalog_and_ranking_truth_table() -> None:
    profiles = load_topic_profiles()
    assert RECOMMENDATION_VERSION == "arxiv-topic-recommendations-2026-08-01-v1"
    assert len(profiles) == 20
    assert len({item.topic_id for item in profiles}) == 20

    for query in ("BCI", "脑机接口"):
        result = search_topic_suggestions(query, limit=10)
        assert result.items[0].profile.topic_id == "brain-computer-interface"
        assert result.items[0].score == 100
        assert {item.category.code for item in result.items[0].profile.categories} == {
            "cs.HC",
            "eess.SP",
            "q-bio.NC",
            "cs.LG",
        }

    ambiguous = search_topic_suggestions("MI", limit=10).items[0]
    assert ambiguous.profile.topic_id == "motor-imagery"
    assert ambiguous.ambiguous_acronym is True
    assert "motor imagery" in ambiguous.profile.suggested_include_keywords

    typo = search_topic_suggestions("brain compter interface", limit=10).items[0]
    assert typo.profile.topic_id == "brain-computer-interface"
    assert typo.score == 40
    assert typo.match_kind == "typo"

    direct = search_topic_suggestions("cs.HC", limit=10)
    assert direct.direct_categories[0].code == "cs.HC"
    unknown = search_topic_suggestions("unmapped-specialty-xyz", limit=10)
    assert unknown.items == ()
    assert unknown.direct_categories == ()
    featured = search_topic_suggestions(None, limit=3)
    assert len(featured.items) == 3
    assert all(item.match_kind == "featured" for item in featured.items)


def test_focused_match_requires_category_and_include_while_exclusion_wins() -> None:
    evidence = TaxonomyMatchEvidence(
        ancestor_ids=(31,),
        source_platform="arxiv",
        source_id="cs.HC",
        display_name="Human-Computer Interaction",
    )
    paper = PaperMatchInput(
        title="Motor imagery brain-computer interface decoding",
        keywords=(),
        topic_ancestor_ids=(evidence.ancestor_ids,),
        taxonomy_evidence=(evidence,),
    )
    focused = MatchFilterSpec(
        include_keywords=("motor imagery",),
        exclude_keywords=(),
        taxonomy_node_ids=(31,),
        match_mode="focused",
    )
    result = match_paper(focused, paper)
    assert result is not None
    assert result.score == 8

    no_label_hit = MatchFilterSpec(
        include_keywords=("speech recognition",),
        exclude_keywords=(),
        taxonomy_node_ids=(31,),
        match_mode="focused",
    )
    assert match_paper(no_label_hit, paper) is None

    no_category = MatchFilterSpec(
        include_keywords=("motor imagery",),
        exclude_keywords=(),
        taxonomy_node_ids=(99,),
        match_mode="focused",
    )
    assert match_paper(no_category, paper) is None

    excluded = MatchFilterSpec(
        include_keywords=("motor imagery",),
        exclude_keywords=("decoding",),
        taxonomy_node_ids=(31,),
        match_mode="focused",
    )
    assert match_paper(excluded, paper) is None

    broad = MatchFilterSpec(
        include_keywords=(),
        exclude_keywords=(),
        taxonomy_node_ids=(31,),
        match_mode="broad",
    )
    assert match_paper(broad, paper) is not None
    with pytest.raises(ValueError, match="Match mode"):
        match_paper(
            MatchFilterSpec(
                include_keywords=(),
                exclude_keywords=(),
                taxonomy_node_ids=(31,),
                match_mode="invalid",
            ),
            paper,
        )


def test_arxiv_production_hosts_and_pacing_are_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Settings, "_load_production_secrets", lambda self: None)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("AUDIT_IP_HASH_KEY", raising=False)
    base = {
        "environment": "production",
        "deployment_mode": "staging",
        "app_domain": "paper-daily.localhost",
        "allowed_origins": ["https://paper-daily.localhost:18443"],
        "trusted_hosts": ["paper-daily.localhost", "api"],
        "redis_url": "redis://localhost:6379/2",
        "celery_broker_url": "redis://localhost:6379/0",
        "celery_result_backend": "redis://localhost:6379/1",
        "session_cookie_secure": True,
        "postgres_password_file": "/run/secrets/postgres_password",
        "crossref_contact_email_file": "/run/secrets/crossref_contact_email",
        "openalex_api_key_file": "/run/secrets/openalex_api_key",
        "audit_ip_hash_key_file": "/run/secrets/audit_ip_hash_key",
    }
    with pytest.raises(ValueError, match="ARXIV_OAI_BASE_URL"):
        Settings(**base, arxiv_oai_base_url="https://attacker.invalid/oai")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        _settings(arxiv_request_interval_seconds=2.99)
    approved = Settings(**base)  # type: ignore[arg-type]
    assert approved.arxiv_request_interval_seconds == 3
    assert datetime.now(UTC).tzinfo is UTC
