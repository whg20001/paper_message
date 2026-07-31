import asyncio
import email.utils
import hashlib
import json
import re
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx
from redis.asyncio import Redis

from app.adapters.base import (
    CatalogJournal,
    JournalAlias,
    RawPaper,
    SourceItemFailure,
    SourcePage,
)
from app.core.config import Settings
from app.core.logging import suppress_sensitive_dependency_request_logs

WORK_SELECT_FIELDS = (
    "DOI",
    "title",
    "author",
    "container-title",
    "ISSN",
    "issn-type",
    "issued",
    "published",
    "published-online",
    "published-print",
    "volume",
    "issue",
    "page",
    "article-number",
    "type",
    "created",
    "deposited",
    "indexed",
    "subject",
)
_WORK_ALLOWED = frozenset(WORK_SELECT_FIELDS)
_FORBIDDEN_KEY_PARTS = (
    "abstract",
    "authorization",
    "body",
    "cookie",
    "email",
    "figure",
    "full-text",
    "full_text",
    "link",
    "pdf",
    "reference",
    "resource",
    "table",
    "token",
)
_DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
QueryValue = str | int | float | bool | None


class CrossrefError(RuntimeError):
    code = "crossref_error"
    retryable = False

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class CrossrefRetryableError(CrossrefError):
    code = "crossref_retryable"
    retryable = True


class CrossrefBlockedError(CrossrefError):
    code = "crossref_blocked"


class CrossrefConfigurationError(CrossrefError):
    code = "crossref_configuration"


def normalize_issn(value: str) -> str:
    compact = value.replace("-", "").strip().upper()
    if (
        len(compact) != 8
        or not compact[:7].isdigit()
        or not (compact[7].isdigit() or compact[7] == "X")
    ):
        raise ValueError("ISSN must contain eight valid characters")
    total = sum(
        int(digit) * weight for digit, weight in zip(compact[:7], range(8, 1, -1), strict=True)
    )
    remainder = (11 - (total % 11)) % 11
    expected = "X" if remainder == 10 else str(remainder)
    if compact[7] != expected:
        raise ValueError("ISSN checksum is invalid")
    return f"{compact[:4]}-{compact[4:]}"


def normalize_doi(value: str) -> str:
    normalized = value.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    normalized = normalized.casefold()
    if not _DOI_PATTERN.fullmatch(normalized):
        raise ValueError("Crossref record has an invalid DOI")
    return normalized


def doi_url(doi: str) -> str:
    return f"https://doi.org/{quote(doi, safe='/')}"


def sanitize_work(item: object) -> RawPaper:
    if not isinstance(item, dict):
        raise ValueError("Crossref work item must be an object")
    selected: dict[str, Any] = {}
    for key, value in item.items():
        if key not in _WORK_ALLOWED or _is_forbidden_key(key):
            continue
        selected[key] = _sanitize_field(key, value)
    doi_value = selected.get("DOI")
    if not isinstance(doi_value, str):
        raise ValueError("Crossref record is missing a DOI")
    return RawPaper(source_record_id=normalize_doi(doi_value), metadata=selected)


def _sanitize_field(key: str, value: object) -> Any:
    if key == "author":
        return _sanitize_authors(value)
    if key == "issn-type":
        return _sanitize_issn_types(value)
    if key in {
        "issued",
        "published",
        "published-online",
        "published-print",
        "created",
        "deposited",
        "indexed",
    }:
        return _sanitize_date(value)
    if key in {"title", "container-title", "ISSN", "subject"}:
        return _scalar_list(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return None


def _scalar_list(value: object) -> list[str | int | float | bool]:
    if isinstance(value, (str, int, float, bool)):
        return [value]
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, (str, int, float, bool))]


def _sanitize_authors(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    authors: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        author: dict[str, Any] = {
            key: field
            for key, field in item.items()
            if key in {"given", "family", "ORCID", "sequence"}
            and isinstance(field, (str, int, float, bool))
            and not _is_forbidden_key(key)
        }
        affiliations = item.get("affiliation")
        if isinstance(affiliations, list):
            author["affiliation"] = [
                {"name": affiliation["name"]}
                for affiliation in affiliations
                if isinstance(affiliation, dict) and isinstance(affiliation.get("name"), str)
            ]
        authors.append(author)
    return authors


def _sanitize_issn_types(value: object) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    return [
        {
            key: field
            for key, field in item.items()
            if key in {"value", "type"} and isinstance(field, str)
        }
        for item in value
        if isinstance(item, dict)
    ]


def _sanitize_date(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, Any] = {}
    date_parts = value.get("date-parts")
    if isinstance(date_parts, list):
        result["date-parts"] = [
            [part for part in row if isinstance(part, int)]
            for row in date_parts
            if isinstance(row, list)
        ]
    if isinstance(value.get("date-time"), str):
        result["date-time"] = value["date-time"]
    if isinstance(value.get("timestamp"), int | float):
        result["timestamp"] = value["timestamp"]
    return result


def _is_forbidden_key(key: str) -> bool:
    normalized = key.casefold().replace("_", "-")
    return any(part in normalized for part in _FORBIDDEN_KEY_PARTS)


def _catalog_journal(item: object) -> CatalogJournal:
    if not isinstance(item, dict):
        raise ValueError("Crossref journal item must be an object")
    aliases_by_issn: dict[str, str] = {}
    typed = item.get("issn-type")
    if isinstance(typed, list):
        for entry in typed:
            if not isinstance(entry, dict) or not isinstance(entry.get("value"), str):
                continue
            try:
                issn = normalize_issn(entry["value"])
            except ValueError:
                continue
            raw_type = str(entry.get("type", "unknown")).casefold()
            media_type = raw_type if raw_type in {"print", "electronic"} else "unknown"
            aliases_by_issn[issn] = media_type
    untyped = item.get("ISSN")
    if isinstance(untyped, list):
        for value in untyped:
            if not isinstance(value, str):
                continue
            try:
                issn = normalize_issn(value)
            except ValueError:
                continue
            aliases_by_issn.setdefault(issn, "unknown")
    if not aliases_by_issn:
        raise ValueError("Crossref journal has no valid ISSN")
    aliases = tuple(
        JournalAlias(issn=issn, media_type=media) for issn, media in sorted(aliases_by_issn.items())
    )
    electronic = [alias.issn for alias in aliases if alias.media_type == "electronic"]
    printed = [alias.issn for alias in aliases if alias.media_type == "print"]
    canonical = min(electronic or printed or [alias.issn for alias in aliases])
    title = item.get("title")
    if not isinstance(title, str) or not title.strip():
        title = canonical
    publisher = item.get("publisher")
    return CatalogJournal(
        title=title.strip()[:500],
        publisher=(
            publisher.strip()[:500] if isinstance(publisher, str) and publisher.strip() else None
        ),
        canonical_issn=canonical,
        aliases=aliases,
    )


class CrossrefClient:
    def __init__(
        self,
        settings: Settings,
        redis: Redis,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.redis = redis
        self._owns_http_client = http_client is None
        timeout = httpx.Timeout(
            connect=settings.crossref_connect_timeout_seconds,
            read=settings.crossref_read_timeout_seconds,
            write=settings.crossref_read_timeout_seconds,
            pool=settings.crossref_connect_timeout_seconds,
        )
        self.http = http_client or httpx.AsyncClient(
            base_url=settings.crossref_base_url, timeout=timeout
        )

    async def __aenter__(self) -> "CrossrefClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._owns_http_client:
            await self.http.aclose()

    async def search_journals(self, query: str, *, rows: int = 20) -> tuple[CatalogJournal, ...]:
        response = await self._request("/journals", {"query": query, "rows": rows})
        items = _message_items(response)
        journals: list[CatalogJournal] = []
        for item in items:
            try:
                journals.append(_catalog_journal(item))
            except ValueError:
                continue
        return tuple(journals)

    async def get_journal(self, issn: str) -> CatalogJournal:
        normalized = normalize_issn(issn)
        response = await self._request(f"/journals/{quote(normalized, safe='')}", {})
        message = response.get("message")
        return _catalog_journal(message)

    async def get_works_page(
        self,
        *,
        issn: str,
        from_updated_at: datetime,
        until_updated_at: datetime,
        cursor: str,
    ) -> SourcePage:
        normalized = normalize_issn(issn)
        response = await self._request(
            f"/journals/{quote(normalized, safe='')}/works",
            {
                "filter": (
                    f"from-update-date:{_crossref_time(from_updated_at)},"
                    f"until-update-date:{_crossref_time(until_updated_at)}"
                ),
                "rows": self.settings.crossref_rows,
                "cursor": cursor,
                "select": ",".join(WORK_SELECT_FIELDS),
            },
        )
        message = response.get("message")
        if not isinstance(message, dict):
            raise CrossrefRetryableError("Crossref response is missing a message")
        raw_items = message.get("items")
        if not isinstance(raw_items, list):
            raise CrossrefRetryableError("Crossref response is missing items")
        items: list[RawPaper] = []
        failures: list[SourceItemFailure] = []
        for raw_item in raw_items:
            try:
                items.append(sanitize_work(raw_item))
            except ValueError as exc:
                failures.append(
                    SourceItemFailure(
                        source_record_id=_failure_record_id(raw_item),
                        error_code="invalid_crossref_item",
                        message=str(exc),
                    )
                )
        next_cursor = message.get("next-cursor")
        return SourcePage(
            items=tuple(items),
            failures=tuple(failures),
            next_cursor=next_cursor if isinstance(next_cursor, str) else None,
            item_count=len(raw_items),
            retrieved_at=datetime.now(UTC),
        )

    async def _request(self, path: str, params: dict[str, QueryValue]) -> dict[str, Any]:
        suppress_sensitive_dependency_request_logs()
        contact = _required_contact(self.settings)
        lock = self.redis.lock("crossref:http:single-flight", timeout=180, blocking_timeout=180)
        acquired = await lock.acquire()
        if not acquired:
            raise CrossrefRetryableError("Crossref request limiter is busy", retry_after=1)
        try:
            await self._pace()
            request_params = {**params, "mailto": contact}
            try:
                response = await self.http.get(
                    path,
                    params=request_params,
                    headers={"User-Agent": f"PaperDaily/0.1 (mailto:{contact})"},
                )
            except httpx.TimeoutException as exc:
                raise CrossrefRetryableError("Crossref request timed out") from exc
            except httpx.NetworkError as exc:
                raise CrossrefRetryableError("Crossref network request failed") from exc
            await self._record_pace(response.headers)
            if response.status_code == 429:
                raise CrossrefRetryableError(
                    "Crossref rate limit reached",
                    retry_after=_retry_after(response.headers.get("retry-after")),
                )
            if response.status_code >= 500:
                raise CrossrefRetryableError("Crossref service is unavailable")
            if response.status_code == 403:
                raise CrossrefBlockedError("Crossref rejected this client")
            if response.status_code in {400, 401}:
                raise CrossrefConfigurationError("Crossref rejected the request configuration")
            if response.status_code >= 400:
                raise CrossrefError(f"Crossref returned HTTP {response.status_code}")
            try:
                payload = response.json()
            except json.JSONDecodeError as exc:
                raise CrossrefRetryableError("Crossref returned malformed JSON") from exc
            if not isinstance(payload, dict):
                raise CrossrefRetryableError("Crossref returned an invalid response")
            return payload
        finally:
            if await lock.owned():
                await lock.release()

    async def _pace(self) -> None:
        raw = await self.redis.get("crossref:http:next-at")
        if raw is None:
            return
        delay = float(raw) - time.time()
        if delay > 0:
            await asyncio.sleep(delay)

    async def _record_pace(self, headers: httpx.Headers) -> None:
        interval = _header_interval(headers)
        await self.redis.set("crossref:http:next-at", str(time.time() + interval), ex=120)


def _failure_record_id(item: object) -> str | None:
    if not isinstance(item, dict) or not isinstance(item.get("DOI"), str):
        return None
    digest = hashlib.sha256(item["DOI"].encode("utf-8")).hexdigest()[:16]
    return f"invalid-doi:{digest}"


def _message_items(payload: dict[str, Any]) -> list[object]:
    message = payload.get("message")
    if not isinstance(message, dict) or not isinstance(message.get("items"), list):
        raise CrossrefRetryableError("Crossref response is missing items")
    return list(message["items"])


def _required_contact(settings: Settings) -> str:
    contact = settings.crossref_contact_email
    is_live = settings.crossref_base_url.rstrip("/") == "https://api.crossref.org"
    if contact is None:
        raise CrossrefConfigurationError("CROSSREF_CONTACT_EMAIL is required")
    domain = contact.rpartition("@")[2].casefold()
    if is_live and domain in {"example.com", "example.net", "example.org"}:
        raise CrossrefConfigurationError("A real Crossref contact email is required for live calls")
    return contact


def _crossref_time(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S")


def _header_interval(headers: httpx.Headers) -> float:
    raw_interval = headers.get("x-rate-limit-interval", "1s").strip().casefold()
    multiplier = 1.0
    if raw_interval.endswith("ms"):
        multiplier = 0.001
        raw_interval = raw_interval[:-2]
    elif raw_interval.endswith("s"):
        raw_interval = raw_interval[:-1]
    try:
        window = max(0.001, float(raw_interval) * multiplier)
        limit = max(1, int(headers.get("x-rate-limit-limit", "1")))
    except ValueError:
        return 1.0
    return max(1.0, window / limit)


def _retry_after(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        try:
            parsed = email.utils.parsedate_to_datetime(raw)
        except (TypeError, ValueError):
            return None
        return max(0.0, (parsed - datetime.now(UTC)).total_seconds())
