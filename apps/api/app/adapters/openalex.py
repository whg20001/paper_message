import asyncio
import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from redis.asyncio import Redis

from app.adapters.base import RawPaper, SourceItemFailure, SourcePage
from app.adapters.crossref import normalize_issn
from app.core.config import Settings
from app.core.logging import suppress_sensitive_dependency_request_logs

WORK_SELECT_FIELDS = (
    "id",
    "doi",
    "title",
    "publication_date",
    "type",
    "authorships",
    "topics",
    "keywords",
    "created_date",
    "updated_date",
)
TOPIC_SELECT_FIELDS = ("id", "display_name", "domain", "field", "subfield")
_FORBIDDEN_KEY_PARTS = (
    "abstract",
    "authorization",
    "body",
    "content",
    "cookie",
    "email",
    "fulltext",
    "full_text",
    "landing",
    "link",
    "location",
    "pdf",
    "raw_affiliation",
    "raw_author",
    "resource",
    "token",
    "url",
)
_OPENALEX_ENTITY_PATTERN = re.compile(r"^[A-Z][1-9][0-9]*$")
QueryValue = str | int | float | bool | None


@dataclass(frozen=True, slots=True)
class OpenAlexSource:
    source_id: str
    display_name: str
    issn_l: str | None
    issns: tuple[str, ...]
    source_type: str | None


@dataclass(frozen=True, slots=True)
class OpenAlexTopic:
    topic: dict[str, str]
    domain: dict[str, str]
    field: dict[str, str]
    subfield: dict[str, str]


class OpenAlexError(RuntimeError):
    code = "openalex_error"
    retryable = False

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class OpenAlexRetryableError(OpenAlexError):
    code = "openalex_retryable"
    retryable = True


class OpenAlexConfigurationError(OpenAlexError):
    code = "openalex_configuration"


class OpenAlexPlanError(OpenAlexError):
    code = "openalex_plan_required"


class OpenAlexNotFoundError(OpenAlexError):
    code = "openalex_not_found"


class OpenAlexCapacityError(OpenAlexError):
    code = "openalex_window_capacity"


def normalize_openalex_id(value: str, *, expected_prefix: str | None = None) -> str:
    candidate = value.strip().rstrip("/").rsplit("/", 1)[-1].upper()
    if not _OPENALEX_ENTITY_PATTERN.fullmatch(candidate):
        raise ValueError("OpenAlex entity ID is invalid")
    if expected_prefix is not None and not candidate.startswith(expected_prefix.upper()):
        raise ValueError("OpenAlex entity type is invalid")
    return candidate


def openalex_url(entity_id: str) -> str:
    return f"https://openalex.org/{normalize_openalex_id(entity_id)}"


def sanitize_work(item: object) -> RawPaper:
    if not isinstance(item, dict):
        raise ValueError("OpenAlex work item must be an object")
    work_id = item.get("id")
    if not isinstance(work_id, str):
        raise ValueError("OpenAlex work is missing an ID")
    normalized_id = normalize_openalex_id(work_id, expected_prefix="W")
    selected: dict[str, Any] = {"id": normalized_id}
    for key in WORK_SELECT_FIELDS:
        if key == "id" or key not in item or _is_forbidden_key(key):
            continue
        value = item[key]
        if key == "authorships":
            selected[key] = _sanitize_authorships(value)
        elif key == "topics":
            selected[key] = _sanitize_topics(value)
        elif key == "keywords":
            selected[key] = _sanitize_keywords(value)
        elif value is None or isinstance(value, (str, int, float, bool)):
            selected[key] = value
    return RawPaper(source_record_id=normalized_id, metadata=selected)


def sanitize_topic(item: object) -> OpenAlexTopic:
    if not isinstance(item, dict):
        raise ValueError("OpenAlex topic must be an object")
    topic = _taxonomy_value("topic", item)
    domain = _taxonomy_value("domain", item.get("domain"))
    field = _taxonomy_value("field", item.get("field"))
    subfield = _taxonomy_value("subfield", item.get("subfield"))
    return OpenAlexTopic(topic=topic, domain=domain, field=field, subfield=subfield)


class OpenAlexClient:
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
            connect=settings.openalex_connect_timeout_seconds,
            read=settings.openalex_read_timeout_seconds,
            write=settings.openalex_read_timeout_seconds,
            pool=settings.openalex_connect_timeout_seconds,
        )
        self.http = http_client or httpx.AsyncClient(
            base_url=settings.openalex_base_url,
            timeout=timeout,
            follow_redirects=False,
        )

    async def __aenter__(self) -> "OpenAlexClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._owns_http_client:
            await self.http.aclose()

    async def get_source_by_issn(self, issn: str) -> OpenAlexSource:
        normalized = normalize_issn(issn)
        payload = await self._request(f"/sources/issn:{normalized}", {})
        return _sanitize_source(payload)

    async def search_topics(self, query: str, *, limit: int) -> tuple[OpenAlexTopic, ...]:
        payload = await self._request(
            "/topics",
            {
                "search": query,
                "per_page": limit,
                "select": ",".join(TOPIC_SELECT_FIELDS),
            },
        )
        results = payload.get("results")
        if not isinstance(results, list):
            raise OpenAlexRetryableError("OpenAlex topic response is missing results")
        topics: list[OpenAlexTopic] = []
        for item in results:
            try:
                topics.append(sanitize_topic(item))
            except ValueError:
                continue
        return tuple(topics)

    async def get_works_page(
        self,
        *,
        source_id: str,
        cursor: str,
        from_publication_date: date | None = None,
        to_publication_date: date | None = None,
    ) -> SourcePage:
        normalized_source = normalize_openalex_id(source_id, expected_prefix="S")
        filters = [f"primary_location.source.id:{normalized_source}"]
        if from_publication_date is not None:
            filters.append(f"from_publication_date:{from_publication_date.isoformat()}")
        if to_publication_date is not None:
            filters.append(f"to_publication_date:{to_publication_date.isoformat()}")
        payload = await self._request(
            "/works",
            {
                "filter": ",".join(filters),
                "sort": "publication_date:desc",
                "per_page": self.settings.openalex_rows,
                "cursor": cursor,
                "select": ",".join(WORK_SELECT_FIELDS),
            },
        )
        raw_items = payload.get("results")
        meta = payload.get("meta")
        if not isinstance(raw_items, list) or not isinstance(meta, dict):
            raise OpenAlexRetryableError("OpenAlex work response is incomplete")
        items: list[RawPaper] = []
        failures: list[SourceItemFailure] = []
        for raw_item in raw_items:
            try:
                items.append(sanitize_work(raw_item))
            except ValueError as exc:
                failures.append(
                    SourceItemFailure(
                        source_record_id=None,
                        error_code="invalid_openalex_item",
                        message=str(exc),
                    )
                )
        next_cursor = meta.get("next_cursor")
        return SourcePage(
            items=tuple(items),
            failures=tuple(failures),
            next_cursor=next_cursor if isinstance(next_cursor, str) else None,
            item_count=len(raw_items),
            retrieved_at=datetime.now(UTC),
        )

    async def _request(self, path: str, params: dict[str, QueryValue]) -> dict[str, Any]:
        key = self.settings.openalex_api_key
        if key is None:
            raise OpenAlexConfigurationError("OPENALEX_API_KEY is required")
        suppress_sensitive_dependency_request_logs()
        lock = self.redis.lock("openalex:http:single-flight", timeout=180, blocking_timeout=180)
        if not await lock.acquire():
            raise OpenAlexRetryableError("OpenAlex request limiter is busy", retry_after=1)
        try:
            await self._pace()
            try:
                response = await self.http.get(path, params={**params, "api_key": key})
            except httpx.TimeoutException as exc:
                raise OpenAlexRetryableError("OpenAlex request timed out") from exc
            except httpx.NetworkError as exc:
                raise OpenAlexRetryableError("OpenAlex network request failed") from exc
            if response.status_code == 301:
                response = await self._follow_merged_redirect(response, key=key)
            await self._record_pace(response.headers)
            if response.status_code == 429:
                error_name = _safe_error_name(response)
                if error_name == "plan upgrade required":
                    raise OpenAlexPlanError("OpenAlex request requires a paid plan")
                raise OpenAlexRetryableError(
                    "OpenAlex quota is temporarily unavailable",
                    retry_after=_quota_retry_after(response.headers),
                )
            if response.status_code >= 500:
                raise OpenAlexRetryableError("OpenAlex service is unavailable")
            if response.status_code == 401:
                raise OpenAlexConfigurationError("OpenAlex rejected the API key")
            if response.status_code == 403:
                raise OpenAlexConfigurationError("OpenAlex rejected the request")
            if response.status_code == 404:
                raise OpenAlexNotFoundError("OpenAlex entity was not found")
            if response.status_code >= 400:
                raise OpenAlexError(f"OpenAlex returned HTTP {response.status_code}")
            try:
                payload = response.json()
            except json.JSONDecodeError as exc:
                raise OpenAlexRetryableError("OpenAlex returned malformed JSON") from exc
            if not isinstance(payload, dict):
                raise OpenAlexRetryableError("OpenAlex returned an invalid response")
            return payload
        finally:
            if await lock.owned():
                await lock.release()

    async def _follow_merged_redirect(
        self, response: httpx.Response, *, key: str
    ) -> httpx.Response:
        location = response.headers.get("location")
        if location is None:
            raise OpenAlexError("OpenAlex merge response is missing a location")
        target = urlparse(location)
        base = urlparse(self.settings.openalex_base_url)
        if (
            target.scheme != "https"
            or target.hostname != base.hostname
            or target.port not in {None, 443}
        ):
            raise OpenAlexError("OpenAlex merge response used an unapproved host")
        try:
            return await self.http.get(location, params={"api_key": key})
        except httpx.TimeoutException as exc:
            raise OpenAlexRetryableError("OpenAlex redirect timed out") from exc
        except httpx.NetworkError as exc:
            raise OpenAlexRetryableError("OpenAlex redirect failed") from exc

    async def _pace(self) -> None:
        raw = await self.redis.get("openalex:http:next-at")
        if raw is None:
            return
        delay = float(raw) - time.time()
        if delay > 0:
            await asyncio.sleep(delay)

    async def _record_pace(self, headers: httpx.Headers) -> None:
        await self.redis.set("openalex:http:next-at", str(time.time() + 1.0), ex=120)
        reset = headers.get("x-ratelimit-reset")
        if reset is not None:
            await self.redis.set("openalex:quota:reset", reset, ex=172800)


def _sanitize_source(payload: dict[str, Any]) -> OpenAlexSource:
    raw_id = payload.get("id")
    if not isinstance(raw_id, str):
        raise OpenAlexRetryableError("OpenAlex source response is missing an ID")
    source_id = normalize_openalex_id(raw_id, expected_prefix="S")
    display_name = payload.get("display_name")
    if not isinstance(display_name, str) or not display_name.strip():
        display_name = source_id
    issns: list[str] = []
    raw_issns = payload.get("issn")
    if isinstance(raw_issns, list):
        for value in raw_issns:
            if not isinstance(value, str):
                continue
            try:
                issns.append(normalize_issn(value))
            except ValueError:
                continue
    issn_l = payload.get("issn_l")
    normalized_issn_l = None
    if isinstance(issn_l, str):
        try:
            normalized_issn_l = normalize_issn(issn_l)
        except ValueError:
            normalized_issn_l = None
    source_type = payload.get("type")
    return OpenAlexSource(
        source_id=source_id,
        display_name=display_name.strip()[:500],
        issn_l=normalized_issn_l,
        issns=tuple(sorted(set(issns))),
        source_type=source_type[:64] if isinstance(source_type, str) else None,
    )


def _sanitize_authorships(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    results: list[dict[str, Any]] = []
    for item in value[:100]:
        if not isinstance(item, dict):
            continue
        author_value = item.get("author")
        author: dict[str, str] = {}
        if isinstance(author_value, dict):
            for key in ("id", "display_name", "orcid"):
                field = author_value.get(key)
                if isinstance(field, str) and not _is_forbidden_key(key):
                    author[key] = field
        institutions: list[dict[str, str]] = []
        raw_institutions = item.get("institutions")
        if isinstance(raw_institutions, list):
            for institution in raw_institutions:
                if isinstance(institution, dict) and isinstance(
                    institution.get("display_name"), str
                ):
                    institutions.append({"display_name": institution["display_name"]})
        result: dict[str, Any] = {"author": author, "institutions": institutions}
        position = item.get("author_position")
        if isinstance(position, str):
            result["author_position"] = position
        results.append(result)
    return results


def _sanitize_topics(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    topics: list[dict[str, Any]] = []
    for item in value[:3]:
        if not isinstance(item, dict):
            continue
        try:
            sanitized: dict[str, Any] = {"topic": _taxonomy_value("topic", item)}
            for level in ("domain", "field", "subfield"):
                sanitized[level] = _taxonomy_value(level, item.get(level))
            if isinstance(item.get("score"), int | float):
                sanitized["score"] = float(item["score"])
            topics.append(sanitized)
        except ValueError:
            continue
    return topics


def _sanitize_keywords(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    keywords: list[dict[str, Any]] = []
    for item in value[:100]:
        if not isinstance(item, dict) or not isinstance(item.get("display_name"), str):
            continue
        result: dict[str, Any] = {"display_name": item["display_name"]}
        if isinstance(item.get("id"), str):
            result["id"] = item["id"]
        if isinstance(item.get("score"), int | float):
            result["score"] = float(item["score"])
        keywords.append(result)
    return keywords


def _taxonomy_value(level: str, value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError(f"OpenAlex {level} is missing")
    raw_id = value.get("id")
    display_name = value.get("display_name")
    if not isinstance(raw_id, str) or not isinstance(display_name, str) or not display_name.strip():
        raise ValueError(f"OpenAlex {level} is incomplete")
    parsed = urlparse(raw_id)
    if level == "topic":
        source_id = normalize_openalex_id(raw_id, expected_prefix="T")
    else:
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) < 2 or not parts[-1].isdigit():
            raise ValueError(f"OpenAlex {level} ID is invalid")
        source_id = f"{parts[-2]}/{parts[-1]}"
    return {"source_id": source_id, "display_name": display_name.strip()[:500]}


def _safe_error_name(response: httpx.Response) -> str | None:
    try:
        payload = response.json()
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    error_name = payload.get("error")
    if not isinstance(error_name, str):
        return None
    return error_name.strip().casefold()


def _quota_retry_after(headers: httpx.Headers) -> float | None:
    retry_after = headers.get("retry-after")
    if retry_after is not None:
        try:
            return min(86400.0, max(0.0, float(retry_after)))
        except ValueError:
            try:
                parsed = parsedate_to_datetime(retry_after)
            except (TypeError, ValueError):
                pass
            else:
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=UTC)
                return min(86400.0, max(0.0, parsed.timestamp() - time.time()))
    reset = headers.get("x-ratelimit-reset")
    if reset is None:
        return None
    try:
        reset_value = float(reset)
    except ValueError:
        return None
    delay = reset_value - time.time() if reset_value > 1000000000 else reset_value
    return min(86400.0, max(0.0, delay))


def _is_forbidden_key(key: str) -> bool:
    normalized = key.casefold().replace("-", "_")
    return any(part in normalized for part in _FORBIDDEN_KEY_PARTS)
