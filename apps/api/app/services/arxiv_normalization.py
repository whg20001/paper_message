import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import unquote, urlparse

from app.adapters.arxiv import parse_arxiv_date
from app.adapters.base import RawPaper
from app.adapters.crossref import normalize_doi
from app.services.arxiv_catalog import load_arxiv_categories, resolve_arxiv_categories


@dataclass(frozen=True, slots=True)
class NormalizedArxivRevision:
    version_number: int
    version_label: str
    submitted_at: datetime


@dataclass(frozen=True, slots=True)
class NormalizedArxivPaper:
    arxiv_id: str
    title: str | None
    normalized_title: str | None
    authors: tuple[str, ...]
    category_codes: tuple[str, ...]
    unknown_category_codes: tuple[str, ...]
    revisions: tuple[NormalizedArxivRevision, ...]
    related_doi: str | None
    source_status: str
    source_updated_at: datetime
    raw_metadata: dict[str, object]

    @property
    def first_submitted_at(self) -> datetime | None:
        return self.revisions[0].submitted_at if self.revisions else None

    @property
    def latest_revision_at(self) -> datetime | None:
        return self.revisions[-1].submitted_at if self.revisions else None


@dataclass(frozen=True, slots=True)
class NormalizedArxivId:
    base_id: str
    version_number: int | None


_MODERN_ID = re.compile(r"(?P<month>\d{4})\.(?P<number>\d{4,5})", re.ASCII)
_LEGACY_ID = re.compile(r"(?P<archive>[a-z-]+(?:\.[a-z-]+)?)/(?P<number>\d{7})", re.ASCII)
_VERSION = re.compile(r"^(?P<base>.+?)(?:v(?P<version>[1-9][0-9]*))?$", re.IGNORECASE)


def normalize_arxiv_id(value: str) -> NormalizedArxivId:
    candidate = unicodedata.normalize("NFKC", value).strip()
    if not candidate:
        raise ValueError("arXiv ID is required")
    if candidate.casefold().startswith("arxiv:"):
        candidate = candidate[6:].strip()
    elif "://" in candidate:
        parsed = urlparse(candidate)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in {"arxiv.org", "www.arxiv.org"}
            or parsed.port not in {None, 443}
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith("/abs/")
        ):
            raise ValueError("arXiv URL is not an approved abstract URL")
        candidate = unquote(parsed.path.removeprefix("/abs/"))
    if (
        candidate.startswith("/")
        or candidate.endswith(".pdf")
        or "?" in candidate
        or "#" in candidate
    ):
        raise ValueError("arXiv ID has an unsupported path or suffix")
    match = _VERSION.fullmatch(candidate)
    if match is None:
        raise ValueError("arXiv ID has an invalid form")
    base = match.group("base").casefold()
    version = int(match.group("version")) if match.group("version") else None
    modern = _MODERN_ID.fullmatch(base)
    if modern is not None:
        yymm = int(modern.group("month"))
        month = yymm % 100
        width = len(modern.group("number"))
        if not 1 <= month <= 12 or yymm < 704:
            raise ValueError("arXiv ID has an invalid month")
        if (yymm <= 1412 and width != 4) or (yymm >= 1501 and width != 5):
            raise ValueError("arXiv ID has an invalid sequence width")
        return NormalizedArxivId(base_id=base, version_number=version)
    legacy = _LEGACY_ID.fullmatch(base)
    if legacy is None:
        raise ValueError("arXiv ID has an invalid form")
    yymm = int(legacy.group("number")[:4])
    if not 1 <= yymm % 100 <= 12 or not (9107 <= yymm <= 9912 or 1 <= yymm <= 703):
        raise ValueError("legacy arXiv ID has an invalid month")
    return NormalizedArxivId(base_id=base, version_number=version)


def normalize_arxiv_paper(raw: RawPaper, *, watched_category_code: str) -> NormalizedArxivPaper:
    normalized_id = normalize_arxiv_id(raw.source_record_id)
    if normalized_id.version_number is not None:
        raise ValueError("OAI arXiv identifier must be versionless")
    metadata = raw.metadata
    metadata_id = metadata.get("id")
    if not isinstance(metadata_id, str):
        raise ValueError("arXiv metadata ID is missing")
    if normalize_arxiv_id(metadata_id).base_id != normalized_id.base_id:
        raise ValueError("arXiv source and metadata identifiers disagree")
    status = metadata.get("source_status")
    if status not in {"active", "deleted"}:
        raise ValueError("arXiv source status is invalid")
    source_updated_at = _oai_time(metadata.get("oai_datestamp"))
    if status == "deleted":
        return NormalizedArxivPaper(
            arxiv_id=normalized_id.base_id,
            title=None,
            normalized_title=None,
            authors=(),
            category_codes=(),
            unknown_category_codes=(),
            revisions=(),
            related_doi=None,
            source_status="deleted",
            source_updated_at=source_updated_at,
            raw_metadata={
                "id": normalized_id.base_id,
                "source_status": "deleted",
                "oai_datestamp": source_updated_at.date().isoformat(),
            },
        )
    title = _text(metadata.get("title"), maximum=10000, label="title")
    authors = _authors(metadata.get("authors"))
    category_codes, unknown = _categories(
        metadata.get("categories"), watched_category_code=watched_category_code
    )
    revisions = _revisions(metadata.get("versions"))
    related_doi = _related_doi(metadata.get("related_doi"))
    raw_metadata: dict[str, object] = {
        "id": normalized_id.base_id,
        "title": title,
        "authors": list(authors),
        "categories": list(category_codes),
        "versions": [
            {
                "version_label": revision.version_label,
                "version_number": revision.version_number,
                "submitted_at": revision.submitted_at.isoformat(),
            }
            for revision in revisions
        ],
        "source_status": "active",
        "oai_datestamp": source_updated_at.date().isoformat(),
    }
    if related_doi is not None:
        raw_metadata["related_doi"] = related_doi
    return NormalizedArxivPaper(
        arxiv_id=normalized_id.base_id,
        title=title,
        normalized_title=_normalize_storage(title),
        authors=authors,
        category_codes=category_codes,
        unknown_category_codes=unknown,
        revisions=revisions,
        related_doi=related_doi,
        source_status="active",
        source_updated_at=source_updated_at,
        raw_metadata=raw_metadata,
    )


def _text(value: object, *, maximum: int, label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"arXiv {label} is missing")
    normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip()
    if not normalized:
        raise ValueError(f"arXiv {label} is empty")
    return normalized[:maximum]


def _normalize_storage(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip().casefold()


def _authors(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError("arXiv authors are missing")
    result: list[str] = []
    for author in value[:100]:
        result.append(_text(author, maximum=500, label="author"))
    if not result:
        raise ValueError("arXiv authors are empty")
    return tuple(result)


def _categories(
    value: object, *, watched_category_code: str
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("arXiv categories are invalid")
    watched = resolve_arxiv_categories([watched_category_code])[0]
    catalog = {category.code.casefold(): category for category in load_arxiv_categories()}
    known: list[str] = []
    unknown: list[str] = []
    seen_known: set[str] = set()
    seen_unknown: set[str] = set()
    for raw_code in value:
        code = raw_code.strip()
        category = catalog.get(code.casefold())
        if category is not None and category.active:
            if category.code not in seen_known:
                seen_known.add(category.code)
                known.append(category.code)
        elif code and code not in seen_unknown:
            seen_unknown.add(code)
            unknown.append(code)
    if watched.code not in known:
        raise ValueError("arXiv record does not contain the watched category")
    return tuple(known), tuple(unknown)


def _revisions(value: object) -> tuple[NormalizedArxivRevision, ...]:
    if not isinstance(value, list) or not value:
        raise ValueError("arXiv revisions are missing")
    revisions: list[NormalizedArxivRevision] = []
    seen: set[int] = set()
    for raw in value:
        if not isinstance(raw, dict):
            raise ValueError("arXiv revision is invalid")
        number = raw.get("version_number")
        label = raw.get("version_label")
        submitted = raw.get("submitted_at")
        if not isinstance(number, int) or number <= 0:
            raise ValueError("arXiv revision number is invalid")
        if label != f"v{number}" or not isinstance(submitted, str):
            raise ValueError("arXiv revision metadata is invalid")
        if number in seen:
            raise ValueError("arXiv revisions contain a duplicate")
        seen.add(number)
        revisions.append(
            NormalizedArxivRevision(
                version_number=number,
                version_label=label,
                submitted_at=parse_arxiv_date(submitted),
            )
        )
    revisions.sort(key=lambda item: item.version_number)
    if [item.version_number for item in revisions] != list(range(1, len(revisions) + 1)):
        raise ValueError("arXiv revisions are not contiguous")
    return tuple(revisions)


def _related_doi(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("arXiv related DOI is invalid")
    try:
        return normalize_doi(value)
    except ValueError as exc:
        raise ValueError("arXiv related DOI is invalid") from exc


def _oai_time(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("arXiv OAI datestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)
        except ValueError as exc:
            raise ValueError("arXiv OAI datestamp is invalid") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
