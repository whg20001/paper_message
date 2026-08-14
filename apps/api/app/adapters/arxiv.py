import asyncio
import re
import time
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from xml.etree.ElementTree import Element, ParseError

import httpx
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from redis.asyncio import Redis

from app.adapters.base import RawPaper, SourceItemFailure, SourcePage
from app.core.config import Settings
from app.core.logging import suppress_sensitive_dependency_request_logs

OAI_NAMESPACE = "http://www.openarchives.org/OAI/2.0/"
ARXIV_RAW_NAMESPACE = "http://arxiv.org/OAI/arXivRaw/"
OAI = f"{{{OAI_NAMESPACE}}}"
ARXIV_RAW = f"{{{ARXIV_RAW_NAMESPACE}}}"


class ArxivError(RuntimeError):
    code = "arxiv_error"
    retryable = False
    retry_after: float | None = None


class ArxivRetryableError(ArxivError):
    code = "arxiv_retryable"
    retryable = True

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ArxivConfigurationError(ArxivError):
    code = "arxiv_configuration"


class ArxivProtocolError(ArxivError):
    code = "arxiv_protocol"


class ArxivCatalogDriftError(ArxivError):
    code = "arxiv_category_catalog_drift"


class ArxivClient:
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
            connect=settings.arxiv_connect_timeout_seconds,
            read=settings.arxiv_read_timeout_seconds,
            write=settings.arxiv_read_timeout_seconds,
            pool=settings.arxiv_connect_timeout_seconds,
        )
        self.http = http_client or httpx.AsyncClient(
            base_url=settings.arxiv_oai_base_url,
            timeout=timeout,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=1, max_keepalive_connections=1),
            headers={"User-Agent": "PaperDaily/0.1 metadata-client"},
        )

    async def __aenter__(self) -> "ArxivClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._owns_http_client:
            await self.http.aclose()

    async def list_records_page(
        self,
        *,
        set_spec: str,
        from_date: date,
        until_date: date,
        resumption_token: str | None = None,
    ) -> SourcePage:
        if resumption_token is None:
            params = {
                "verb": "ListRecords",
                "metadataPrefix": "arXivRaw",
                "set": set_spec,
                "from": from_date.isoformat(),
                "until": until_date.isoformat(),
            }
        else:
            params = {"verb": "ListRecords", "resumptionToken": resumption_token}
        payload = await self._request(params)
        return parse_list_records(payload)

    async def _request(self, params: dict[str, str]) -> bytes:
        if not self.settings.arxiv_live_enabled:
            raise ArxivConfigurationError("arXiv live requests are disabled")
        suppress_sensitive_dependency_request_logs()
        lock = self.redis.lock("arxiv:http:single-flight", timeout=180, blocking_timeout=180)
        if not await lock.acquire():
            raise ArxivRetryableError("arXiv request limiter is busy", retry_after=1)
        try:
            await self._pace()
            try:
                total_timeout = (
                    self.settings.arxiv_connect_timeout_seconds
                    + self.settings.arxiv_read_timeout_seconds
                    + 5
                )
                async with asyncio.timeout(total_timeout):
                    async with self.http.stream("GET", ".", params=params) as response:
                        await self._record_pace()
                        if 300 <= response.status_code < 400:
                            raise ArxivProtocolError("arXiv OAI redirect was rejected")
                        if response.status_code == 429:
                            raise ArxivRetryableError(
                                "arXiv OAI rate limit reached",
                                retry_after=_retry_after(response.headers),
                            )
                        if response.status_code == 503:
                            raise ArxivRetryableError(
                                "arXiv OAI service is temporarily unavailable",
                                retry_after=_retry_after(response.headers),
                            )
                        if response.status_code >= 500:
                            raise ArxivRetryableError("arXiv OAI service is unavailable")
                        if response.status_code in {401, 403}:
                            raise ArxivConfigurationError("arXiv OAI rejected the request")
                        if response.status_code >= 400:
                            raise ArxivProtocolError(
                                f"arXiv OAI returned HTTP {response.status_code}"
                            )
                        chunks: list[bytes] = []
                        size = 0
                        async for chunk in response.aiter_bytes():
                            size += len(chunk)
                            if size > self.settings.arxiv_response_max_bytes:
                                raise ArxivRetryableError(
                                    "arXiv OAI response exceeded the size limit"
                                )
                            chunks.append(chunk)
                        return b"".join(chunks)
            except (TimeoutError, httpx.TimeoutException) as exc:
                raise ArxivRetryableError("arXiv OAI request timed out") from exc
            except httpx.NetworkError as exc:
                raise ArxivRetryableError("arXiv OAI network request failed") from exc
        finally:
            if await lock.owned():
                await lock.release()

    async def _pace(self) -> None:
        raw = await self.redis.get("arxiv:http:next-at")
        if raw is None:
            return
        try:
            delay = float(raw) - time.time()
        except ValueError:
            delay = 0
        if delay > 0:
            await asyncio.sleep(delay)

    async def _record_pace(self) -> None:
        interval = self.settings.arxiv_request_interval_seconds
        await self.redis.set("arxiv:http:next-at", str(time.time() + interval), ex=300)


def parse_list_records(payload: bytes) -> SourcePage:
    upper = payload.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ArxivProtocolError("arXiv OAI XML declarations were rejected")
    try:
        root = fromstring(payload)
    except (DefusedXmlException, ParseError) as exc:
        raise ArxivRetryableError("arXiv OAI returned malformed XML") from exc
    if root.tag != f"{OAI}OAI-PMH":
        raise ArxivProtocolError("arXiv OAI response has an unexpected root")
    _require_known_children(
        root,
        {f"{OAI}responseDate", f"{OAI}request", f"{OAI}ListRecords", f"{OAI}error"},
        "OAI response",
    )
    oai_error = root.find(f"{OAI}error")
    if oai_error is not None:
        code = oai_error.attrib.get("code", "unknown")
        if code == "noRecordsMatch":
            return SourcePage(
                items=(),
                failures=(),
                next_cursor=None,
                item_count=0,
                retrieved_at=datetime.now(UTC),
            )
        if code == "badResumptionToken":
            raise ArxivRetryableError("arXiv OAI resumption token expired")
        if code in {"badArgument", "cannotDisseminateFormat", "noSetHierarchy"}:
            raise ArxivConfigurationError(f"arXiv OAI rejected protocol parameters ({code})")
        raise ArxivProtocolError(f"arXiv OAI returned protocol error ({code})")
    listing = root.find(f"{OAI}ListRecords")
    if listing is None:
        raise ArxivRetryableError("arXiv OAI response is missing ListRecords")
    _require_known_children(
        listing,
        {f"{OAI}record", f"{OAI}resumptionToken"},
        "OAI ListRecords",
    )
    items: list[RawPaper] = []
    failures: list[SourceItemFailure] = []
    records = listing.findall(f"{OAI}record")
    for record in records:
        try:
            items.append(_project_record(record))
        except ValueError as exc:
            failures.append(
                SourceItemFailure(
                    source_record_id=_safe_header_id(record),
                    error_code="invalid_arxiv_item",
                    message=str(exc),
                )
            )
    token_element = listing.find(f"{OAI}resumptionToken")
    token = token_element.text.strip() if token_element is not None and token_element.text else None
    return SourcePage(
        items=tuple(items),
        failures=tuple(failures),
        next_cursor=token or None,
        item_count=len(records),
        retrieved_at=datetime.now(UTC),
    )


def _project_record(record: Element) -> RawPaper:
    _require_known_children(
        record,
        {f"{OAI}header", f"{OAI}metadata", f"{OAI}about"},
        "OAI record",
    )
    header = record.find(f"{OAI}header")
    if header is None:
        raise ValueError("arXiv record has no OAI header")
    _require_known_attributes(header, {"status"}, "OAI header")
    _require_known_children(
        header,
        {f"{OAI}identifier", f"{OAI}datestamp", f"{OAI}setSpec"},
        "OAI header",
    )
    source_record_id = _header_id(header)
    datestamp = _required_text(header, f"{OAI}datestamp", "OAI datestamp")
    status = header.attrib.get("status", "active")
    if status == "deleted":
        return RawPaper(
            source_record_id=source_record_id,
            metadata={
                "id": source_record_id,
                "source_status": "deleted",
                "oai_datestamp": datestamp,
            },
        )
    if status != "active":
        raise ValueError("arXiv record has an unsupported source status")
    metadata = record.find(f"{OAI}metadata")
    raw = metadata.find(f"{ARXIV_RAW}arXivRaw") if metadata is not None else None
    if raw is None:
        raise ValueError("arXiv record has no arXivRaw metadata")
    if metadata is None or len(metadata) != 1:
        raise ArxivProtocolError("arXiv OAI metadata wrapper has an unexpected shape")
    _require_known_children(
        raw,
        {
            f"{ARXIV_RAW}id",
            f"{ARXIV_RAW}submitter",
            f"{ARXIV_RAW}authors",
            f"{ARXIV_RAW}title",
            f"{ARXIV_RAW}comments",
            f"{ARXIV_RAW}journal-ref",
            f"{ARXIV_RAW}doi",
            f"{ARXIV_RAW}report-no",
            f"{ARXIV_RAW}categories",
            f"{ARXIV_RAW}license",
            f"{ARXIV_RAW}abstract",
            f"{ARXIV_RAW}version",
        },
        "arXivRaw metadata",
    )
    metadata_id = _required_text(raw, f"{ARXIV_RAW}id", "metadata ID")
    if metadata_id.casefold() != source_record_id.casefold():
        raise ValueError("arXiv OAI and metadata identifiers disagree")
    title = _required_text(raw, f"{ARXIV_RAW}title", "title")
    authors_text = _required_text(raw, f"{ARXIV_RAW}authors", "authors")
    categories_text = _required_text(raw, f"{ARXIV_RAW}categories", "categories")
    versions: list[dict[str, str | int]] = []
    for version in raw.findall(f"{ARXIV_RAW}version"):
        _require_known_attributes(version, {"version"}, "arXivRaw version")
        _require_known_children(
            version,
            {
                f"{ARXIV_RAW}date",
                f"{ARXIV_RAW}size",
                f"{ARXIV_RAW}source_type",
            },
            "arXivRaw version",
        )
        label = version.attrib.get("version", "").strip()
        match = re.fullmatch(r"v([1-9][0-9]*)", label)
        if match is None:
            raise ValueError("arXiv record has an invalid version label")
        submitted = _required_text(version, f"{ARXIV_RAW}date", "version date")
        versions.append(
            {
                "version_label": label,
                "version_number": int(match.group(1)),
                "submitted_at": submitted,
            }
        )
    doi_element = raw.find(f"{ARXIV_RAW}doi")
    related_doi = doi_element.text.strip() if doi_element is not None and doi_element.text else None
    return RawPaper(
        source_record_id=source_record_id,
        metadata={
            "id": source_record_id,
            "title": _plain_text(title, 10000),
            "authors": _authors(authors_text),
            "categories": _categories(categories_text),
            "versions": versions,
            "related_doi": related_doi,
            "source_status": "active",
            "oai_datestamp": datestamp,
        },
    )


def _header_id(header: Element) -> str:
    identifier = _required_text(header, f"{OAI}identifier", "OAI identifier")
    prefix = "oai:arXiv.org:"
    if not identifier.startswith(prefix):
        raise ValueError("arXiv record has an invalid OAI identifier")
    value = identifier[len(prefix) :].strip()
    if not value:
        raise ValueError("arXiv record has an empty OAI identifier")
    return value


def _safe_header_id(record: Element) -> str | None:
    header = record.find(f"{OAI}header")
    if header is None:
        return None
    try:
        return _header_id(header)[:255]
    except ValueError:
        return None


def _require_known_children(parent: Element, allowed: set[str], label: str) -> None:
    if any(child.tag not in allowed for child in parent):
        raise ArxivProtocolError(f"{label} contains an unexpected element")


def _require_known_attributes(parent: Element, allowed: set[str], label: str) -> None:
    if any(attribute not in allowed for attribute in parent.attrib):
        raise ArxivProtocolError(f"{label} contains an unexpected attribute")


def _required_text(parent: Element, tag: str, label: str) -> str:
    element = parent.find(tag)
    if element is None or element.text is None or not element.text.strip():
        raise ValueError(f"arXiv record has no usable {label}")
    return element.text.strip()


def _plain_text(value: str, limit: int) -> str:
    normalized = re.sub(r"\s+", " ", value).strip()
    if not normalized:
        raise ValueError("arXiv record has empty text")
    return normalized[:limit]


def _authors(value: str) -> list[str]:
    normalized = _plain_text(value, 20000)
    parts = re.split(r"\s+and\s+", normalized, flags=re.IGNORECASE)
    return [part.strip()[:500] for part in parts if part.strip()][:100]


def _categories(value: str) -> list[str]:
    categories = [part for part in value.split() if part]
    if not categories:
        raise ValueError("arXiv record has no categories")
    return list(dict.fromkeys(categories))[:100]


def parse_arxiv_date(value: str) -> datetime:
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("arXiv record has an invalid version date") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def arxiv_abs_url(arxiv_id: str, *, base_url: str = "https://arxiv.org/abs") -> str:
    base = urlparse(base_url)
    if base.scheme != "https" or base.hostname != "arxiv.org" or base.port not in {None, 443}:
        raise ValueError("arXiv abs base URL is not approved")
    return f"{base_url.rstrip('/')}/{arxiv_id}"


def _retry_after(headers: httpx.Headers) -> float | None:
    raw = headers.get("retry-after")
    if raw is None:
        return None
    try:
        return min(86400.0, max(0.0, float(raw)))
    except ValueError:
        try:
            return min(
                86400.0,
                max(
                    0.0,
                    (
                        parsedate_to_datetime(raw).astimezone(UTC) - datetime.now(UTC)
                    ).total_seconds(),
                ),
            )
        except (TypeError, ValueError):
            return None
