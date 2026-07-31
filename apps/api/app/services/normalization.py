import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.adapters.base import RawPaper
from app.adapters.crossref import doi_url, normalize_doi


@dataclass(frozen=True, slots=True)
class NormalizedAuthor:
    order: int
    given_name: str | None
    family_name: str | None
    display_name: str
    orcid: str | None
    affiliation: str | None


@dataclass(frozen=True, slots=True)
class NormalizedPaper:
    doi: str
    title: str
    normalized_title: str
    container_title: str | None
    work_type: str | None
    issued_date: str | None
    published_date: str | None
    published_online_date: str | None
    published_print_date: str | None
    volume: str | None
    issue: str | None
    pages: str | None
    article_number: str | None
    official_url: str
    authors: tuple[NormalizedAuthor, ...]
    subjects: tuple[str, ...]
    source_created_at: datetime | None
    source_deposited_at: datetime | None
    source_indexed_at: datetime | None
    raw_metadata: dict[str, Any]


def normalize_crossref_paper(raw: RawPaper) -> NormalizedPaper:
    metadata = raw.metadata
    doi = normalize_doi(raw.source_record_id)
    title = _first_string(metadata.get("title"), 10000)
    if title is None:
        raise ValueError("Crossref record has no usable title")
    authors = _authors(metadata.get("author"))
    subjects = _string_list(metadata.get("subject"), 500)
    return NormalizedPaper(
        doi=doi,
        title=title,
        normalized_title=_normalize_text(title),
        container_title=_first_string(metadata.get("container-title"), 500),
        work_type=_plain_string(metadata.get("type"), 64),
        issued_date=_date_parts(metadata.get("issued")),
        published_date=_date_parts(metadata.get("published")),
        published_online_date=_date_parts(metadata.get("published-online")),
        published_print_date=_date_parts(metadata.get("published-print")),
        volume=_plain_string(metadata.get("volume"), 64),
        issue=_plain_string(metadata.get("issue"), 64),
        pages=_plain_string(metadata.get("page"), 64),
        article_number=_plain_string(metadata.get("article-number"), 128),
        official_url=doi_url(doi),
        authors=authors,
        subjects=subjects,
        source_created_at=_source_time(metadata.get("created")),
        source_deposited_at=_source_time(metadata.get("deposited")),
        source_indexed_at=_source_time(metadata.get("indexed")),
        raw_metadata=metadata,
    )


def _normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    return re.sub(r"\s+", " ", normalized).strip().casefold()


def _plain_string(value: object, maximum: int) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip()
    return normalized[:maximum] if normalized else None


def _first_string(value: object, maximum: int) -> str | None:
    if isinstance(value, str):
        return _plain_string(value, maximum)
    if isinstance(value, list):
        for item in value:
            result = _plain_string(item, maximum)
            if result:
                return result
    return None


def _string_list(value: object, maximum: int) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        normalized = _plain_string(item, maximum)
        if normalized and normalized.casefold() not in seen:
            seen.add(normalized.casefold())
            result.append(normalized)
    return tuple(result)


def _date_parts(value: object) -> str | None:
    if not isinstance(value, dict):
        return None
    all_parts = value.get("date-parts")
    if not isinstance(all_parts, list) or not all_parts or not isinstance(all_parts[0], list):
        return None
    parts = all_parts[0]
    if not parts or not isinstance(parts[0], int) or not 1 <= parts[0] <= 9999:
        return None
    result = f"{parts[0]:04d}"
    if len(parts) >= 2 and isinstance(parts[1], int) and 1 <= parts[1] <= 12:
        result += f"-{parts[1]:02d}"
    else:
        return result
    if len(parts) >= 3 and isinstance(parts[2], int) and 1 <= parts[2] <= 31:
        result += f"-{parts[2]:02d}"
    return result


def _source_time(value: object) -> datetime | None:
    if not isinstance(value, dict):
        return None
    iso_value = value.get("date-time")
    if isinstance(iso_value, str):
        try:
            return datetime.fromisoformat(iso_value.replace("Z", "+00:00")).astimezone(UTC)
        except ValueError:
            pass
    timestamp = value.get("timestamp")
    if isinstance(timestamp, int | float):
        try:
            return datetime.fromtimestamp(timestamp / 1000, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None
    return None


def _authors(value: object) -> tuple[NormalizedAuthor, ...]:
    if not isinstance(value, list):
        return ()
    result: list[NormalizedAuthor] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            continue
        given = _plain_string(item.get("given"), 255)
        family = _plain_string(item.get("family"), 255)
        display = " ".join(part for part in (given, family) if part) or "Unknown author"
        affiliation_names: list[str] = []
        affiliations = item.get("affiliation")
        if isinstance(affiliations, list):
            for affiliation in affiliations:
                if isinstance(affiliation, dict):
                    name = _plain_string(affiliation.get("name"), 500)
                    if name:
                        affiliation_names.append(name)
        orcid = _plain_string(item.get("ORCID"), 64)
        result.append(
            NormalizedAuthor(
                order=index,
                given_name=given,
                family_name=family,
                display_name=display[:500],
                orcid=orcid,
                affiliation="; ".join(affiliation_names)[:500] or None,
            )
        )
    return tuple(result)
