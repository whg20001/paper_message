from datetime import UTC, datetime
from typing import Any, cast

import httpx
import pytest
from fastapi import Response
from pydantic import ValidationError
from redis.asyncio import Redis

from app.adapters.base import RawPaper
from app.adapters.crossref import (
    CrossrefBlockedError,
    CrossrefClient,
    CrossrefRetryableError,
    doi_url,
    normalize_doi,
    normalize_issn,
    sanitize_work,
)
from app.core.config import Settings
from app.security.passwords import (
    PasswordRejectedError,
    hash_password,
    normalize_email,
    validate_password,
    verify_password,
)
from app.security.sessions import set_session_cookie
from app.services.normalization import normalize_crossref_paper


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "database_url": "postgresql+psycopg://test:test@localhost/test",
        "redis_url": "redis://localhost:6379/2",
        "celery_broker_url": "memory://",
        "celery_result_backend": "cache+memory://",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_password_email_and_argon2_policy() -> None:
    email = normalize_email(" Researcher@EXAMPLE.com ")
    assert email == "researcher@example.com"
    password = "A long research passphrase 42!"  # noqa: S105
    password_hash = hash_password(password, email=email)

    assert password_hash.startswith("$argon2id$")
    assert verify_password(password_hash, password)
    assert not verify_password(password_hash, "not the right password")
    assert not verify_password(None, password)

    with pytest.raises(PasswordRejectedError):
        validate_password("too short")
    with pytest.raises(PasswordRejectedError):
        validate_password("researcher has a long password", email=email)


def test_production_rejects_insecure_cookie_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Settings, "_load_production_secrets", lambda self: None)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("AUDIT_IP_HASH_KEY", raising=False)
    production_values = {
        "environment": "production",
        "deployment_mode": "staging",
        "app_domain": "paper-daily.localhost",
        "allowed_origins": ["https://paper-daily.localhost:18443"],
        "trusted_hosts": ["paper-daily.localhost", "api"],
        "database_url": "",
        "audit_ip_hash_key": "",
        "postgres_password_file": "/run/secrets/postgres_password",
        "crossref_contact_email_file": "/run/secrets/crossref_contact_email",
        "openalex_api_key_file": "/run/secrets/openalex_api_key",
        "audit_ip_hash_key_file": "/run/secrets/audit_ip_hash_key",
    }
    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        settings(**production_values, session_cookie_secure=False)
    production = settings(**production_values, session_cookie_secure=True)
    assert production.session_cookie_name.startswith("__Host-")
    response = Response()
    set_session_cookie(response, production, "raw-session-value")
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("__Host-paper_daily_session=")
    assert "HttpOnly" in cookie
    assert "Path=/" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" in cookie


def test_issn_and_doi_normalization() -> None:
    assert normalize_issn("1548-7091") == "1548-7091"
    assert normalize_doi("https://doi.org/10.1000/ABC") == "10.1000/abc"
    assert doi_url("10.1000/a b") == "https://doi.org/10.1000/a%20b"
    with pytest.raises(ValueError, match="checksum"):
        normalize_issn("1548-7092")
    with pytest.raises(ValueError, match="DOI"):
        normalize_doi("not-a-doi")


def test_sanitizer_removes_forbidden_and_unknown_fields_before_domain() -> None:
    raw = sanitize_work(
        {
            "DOI": "10.1000/example",
            "title": ["Allowed title"],
            "author": [
                {
                    "given": "Ada",
                    "family": "Lovelace",
                    "email": "author-private@example.com",
                    "authenticated-orcid": True,
                    "affiliation": [{"name": "Public University", "token": "drop"}],
                }
            ],
            "abstract": "must not cross the boundary",
            "link": [{"URL": "https://publisher.invalid/file.pdf"}],
            "resource": {"primary": {"URL": "https://publisher.invalid"}},
            "reference": [{"DOI": "10.1/secret"}],
            "unexpected": "drop",
        }
    )

    serialized = str(raw.metadata).casefold()
    assert raw.metadata["title"] == ["Allowed title"]
    assert "abstract" not in serialized
    assert "link" not in serialized
    assert "resource" not in serialized
    assert "reference" not in serialized
    assert "token" not in serialized
    assert "email" not in serialized
    assert "authenticated" not in serialized
    assert "unexpected" not in serialized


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


def _fake_redis() -> Redis:
    return cast(Redis, cast(Any, _FakeRedis()))


async def test_crossref_429_and_403_have_safe_failure_classes() -> None:
    responses = iter(
        [
            httpx.Response(429, headers={"Retry-After": "3"}, json={"message": {}}),
            httpx.Response(403, text="blocked response body must not be retained"),
        ]
    )

    async def handler(_: httpx.Request) -> httpx.Response:
        return next(responses)

    http = httpx.AsyncClient(
        base_url="https://crossref.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = CrossrefClient(
        settings(
            crossref_base_url="https://crossref.stub.invalid",
            crossref_contact_email="fixture@example.com",
        ),
        _fake_redis(),
        http_client=http,
    )
    try:
        with pytest.raises(CrossrefRetryableError) as retry:
            await client.search_journals("example")
        assert retry.value.retry_after == 3
        with pytest.raises(CrossrefBlockedError):
            await client.search_journals("example")
    finally:
        await http.aclose()


@pytest.mark.parametrize("failure_kind", ["server", "malformed", "timeout", "rate-without-header"])
async def test_crossref_retryable_failures_do_not_expose_response_bodies(
    failure_kind: str,
) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if failure_kind == "server":
            return httpx.Response(503, text="private upstream response body")
        if failure_kind == "malformed":
            return httpx.Response(200, content=b"not-json")
        if failure_kind == "rate-without-header":
            return httpx.Response(429, json={"message": {}})
        raise httpx.ReadTimeout("fixture timeout", request=request)

    http = httpx.AsyncClient(
        base_url="https://crossref.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = CrossrefClient(
        settings(
            crossref_base_url="https://crossref.stub.invalid",
            crossref_contact_email="fixture@example.com",
        ),
        _fake_redis(),
        http_client=http,
    )
    try:
        with pytest.raises(CrossrefRetryableError) as failure:
            await client.search_journals("example")
        assert "private upstream" not in str(failure.value)
        if failure_kind == "rate-without-header":
            assert failure.value.retry_after is None
    finally:
        await http.aclose()


async def test_crossref_page_uses_ephemeral_cursor_and_sanitized_items() -> None:
    seen_cursor: str | None = None
    seen_filter: str | None = None

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen_cursor, seen_filter
        seen_cursor = request.url.params.get("cursor")
        seen_filter = request.url.params.get("filter")
        return httpx.Response(
            200,
            headers={"x-rate-limit-limit": "50", "x-rate-limit-interval": "1s"},
            json={
                "message": {
                    "items": [
                        {
                            "DOI": "10.1000/page",
                            "title": ["Page item"],
                            "abstract": "drop",
                            "link": [{"URL": "https://publisher.invalid/file.pdf"}],
                        }
                    ],
                    "next-cursor": "temporary-next-cursor",
                }
            },
        )

    http = httpx.AsyncClient(
        base_url="https://crossref.stub.invalid",
        transport=httpx.MockTransport(handler),
    )
    client = CrossrefClient(
        settings(
            crossref_base_url="https://crossref.stub.invalid",
            crossref_contact_email="fixture@example.com",
            crossref_rows=1,
        ),
        _fake_redis(),
        http_client=http,
    )
    try:
        page = await client.get_works_page(
            issn="1548-7091",
            from_updated_at=datetime(2026, 7, 30, tzinfo=UTC),
            until_updated_at=datetime(2026, 7, 31, tzinfo=UTC),
            cursor="*",
        )
        assert seen_cursor == "*"
        assert seen_filter == (
            "from-update-date:2026-07-30T00:00:00,until-update-date:2026-07-31T00:00:00"
        )
        assert page.item_count == 1
        assert page.next_cursor == "temporary-next-cursor"
        assert page.items[0].metadata == {"DOI": "10.1000/page", "title": ["Page item"]}
    finally:
        await http.aclose()


def test_normalizer_handles_partial_dates_and_missing_authors() -> None:
    paper = normalize_crossref_paper(
        RawPaper(
            source_record_id="10.1000/example",
            metadata={
                "DOI": "10.1000/example",
                "title": ["  An   Allowed Title  "],
                "container-title": ["Journal"],
                "issued": {"date-parts": [[2026, 7]]},
                "published-print": {"date-parts": [[2025]]},
                "subject": ["Materials", "materials"],
                "indexed": {"date-time": "2026-07-31T00:00:00Z"},
            },
        )
    )

    assert paper.title == "An Allowed Title"
    assert paper.normalized_title == "an allowed title"
    assert paper.issued_date == "2026-07"
    assert paper.published_print_date == "2025"
    assert paper.authors == ()
    assert paper.subjects == ("Materials",)
    assert paper.source_indexed_at == datetime(2026, 7, 31, tzinfo=UTC)

    with pytest.raises(ValueError, match="title"):
        normalize_crossref_paper(
            RawPaper(
                source_record_id="10.1000/no-title",
                metadata={"DOI": "10.1000/no-title", "title": []},
            )
        )
