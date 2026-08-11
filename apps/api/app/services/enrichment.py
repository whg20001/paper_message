import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import RawPaper
from app.adapters.crossref import doi_url, normalize_doi
from app.adapters.openalex import openalex_url
from app.models.paper import Paper, PaperAuthor, PaperKeyword, PaperSourceRecord
from app.models.taxonomy import PaperTopic
from app.repositories.paper_identity import add_paper_identifier, resolve_paper_identity
from app.repositories.taxonomy import upsert_taxonomy_path
from app.security.sessions import utc_now
from app.services.normalization import NormalizedAuthor


@dataclass(frozen=True, slots=True)
class NormalizedOpenAlexTopic:
    domain: dict[str, str]
    field: dict[str, str]
    subfield: dict[str, str]
    topic: dict[str, str]
    score: float | None


@dataclass(frozen=True, slots=True)
class NormalizedOpenAlexPaper:
    work_id: str
    doi: str | None
    title: str
    normalized_title: str
    published_date: str | None
    work_type: str | None
    authors: tuple[NormalizedAuthor, ...]
    keywords: tuple[str, ...]
    topics: tuple[NormalizedOpenAlexTopic, ...]
    source_created_at: datetime | None
    source_updated_at: datetime | None
    raw_metadata: dict[str, Any]


def normalize_openalex_paper(raw: RawPaper) -> NormalizedOpenAlexPaper:
    metadata = raw.metadata
    title = _plain_string(metadata.get("title"), 10000)
    if title is None:
        raise ValueError("OpenAlex record has no usable title")
    doi = None
    if isinstance(metadata.get("doi"), str) and metadata["doi"].strip():
        try:
            doi = normalize_doi(metadata["doi"])
        except ValueError as exc:
            raise ValueError("OpenAlex record has an invalid DOI") from exc
    published_date = _date_string(metadata.get("publication_date"))
    return NormalizedOpenAlexPaper(
        work_id=raw.source_record_id,
        doi=doi,
        title=title,
        normalized_title=_storage_normalize(title),
        published_date=published_date,
        work_type=_plain_string(metadata.get("type"), 64),
        authors=_authors(metadata.get("authorships")),
        keywords=_keywords(metadata.get("keywords")),
        topics=_topics(metadata.get("topics")),
        source_created_at=_source_time(metadata.get("created_date")),
        source_updated_at=_source_time(metadata.get("updated_date")),
        raw_metadata=metadata,
    )


async def upsert_openalex_paper(
    db: AsyncSession,
    *,
    journal_id: int,
    paper: NormalizedOpenAlexPaper,
) -> int:
    resolution = await resolve_paper_identity(
        db,
        source_platform="openalex",
        source_record_id=paper.work_id,
        doi=paper.doi,
    )
    now = utc_now()
    paper_model = await db.get(Paper, resolution.paper_id) if resolution.paper_id else None
    if paper_model is None:
        paper_model = Paper(
            doi=paper.doi,
            title=paper.title,
            normalized_title=paper.normalized_title,
            journal_id=journal_id,
            container_title=None,
            work_type=paper.work_type,
            issued_date=None,
            published_date=paper.published_date,
            published_online_date=None,
            published_print_date=None,
            volume=None,
            issue=None,
            pages=None,
            article_number=None,
            official_url=doi_url(paper.doi) if paper.doi else openalex_url(paper.work_id),
            record_kind="unknown",
            first_seen_at=now,
            last_verified_at=now,
            updated_at=now,
        )
        db.add(paper_model)
        await db.flush()
    else:
        has_crossref = await db.scalar(
            select(PaperSourceRecord.id)
            .where(
                PaperSourceRecord.paper_id == paper_model.id,
                PaperSourceRecord.source_platform == "crossref",
            )
            .limit(1)
        )
        if has_crossref is None:
            paper_model.title = paper.title
            paper_model.normalized_title = paper.normalized_title
            paper_model.journal_id = journal_id
            paper_model.work_type = paper.work_type
            paper_model.published_date = paper.published_date
        if paper.doi is not None and paper_model.doi is None:
            paper_model.doi = paper.doi
            paper_model.official_url = doi_url(paper.doi)
        paper_model.last_verified_at = now
        paper_model.updated_at = now
        await db.flush()

    paper_id = paper_model.id
    await add_paper_identifier(
        db,
        paper_id=paper_id,
        scheme="openalex",
        normalized_value=paper.work_id,
        source_platform="openalex",
    )
    if paper.doi is not None:
        await add_paper_identifier(
            db,
            paper_id=paper_id,
            scheme="doi",
            normalized_value=paper.doi,
            source_platform="openalex",
        )
    await db.execute(
        insert(PaperSourceRecord)
        .values(
            paper_id=paper_id,
            source_platform="openalex",
            source_record_id=paper.work_id,
            source_status="active",
            raw_metadata=paper.raw_metadata,
            source_created_at=paper.source_created_at,
            source_updated_at=paper.source_updated_at,
            retrieved_at=now,
        )
        .on_conflict_do_update(
            constraint="uq_paper_source_record_identity",
            set_={
                "paper_id": paper_id,
                "source_status": "active",
                "raw_metadata": paper.raw_metadata,
                "source_created_at": paper.source_created_at,
                "source_updated_at": paper.source_updated_at,
                "retrieved_at": now,
            },
        )
    )
    await _replace_openalex_authors(db, paper_id=paper_id, authors=paper.authors)
    await _replace_openalex_keywords(db, paper_id=paper_id, keywords=paper.keywords)
    await _replace_openalex_topics(db, paper_id=paper_id, topics=paper.topics, now=now)
    return paper_id


async def _replace_openalex_authors(
    db: AsyncSession, *, paper_id: int, authors: tuple[NormalizedAuthor, ...]
) -> None:
    await db.execute(
        delete(PaperAuthor).where(
            PaperAuthor.paper_id == paper_id,
            PaperAuthor.source_platform == "openalex",
        )
    )
    if authors:
        await db.execute(
            insert(PaperAuthor),
            [
                {
                    "paper_id": paper_id,
                    "author_order": author.order,
                    "source_platform": "openalex",
                    "given_name": author.given_name,
                    "family_name": author.family_name,
                    "display_name": author.display_name,
                    "orcid": author.orcid,
                    "affiliation": author.affiliation,
                }
                for author in authors
            ],
        )


async def _replace_openalex_keywords(
    db: AsyncSession, *, paper_id: int, keywords: tuple[str, ...]
) -> None:
    await db.execute(
        delete(PaperKeyword).where(
            PaperKeyword.paper_id == paper_id,
            PaperKeyword.source_platform == "openalex",
        )
    )
    if keywords:
        await db.execute(
            insert(PaperKeyword),
            [
                {
                    "paper_id": paper_id,
                    "value": keyword,
                    "normalized_value": _match_normalize(keyword),
                    "keyword_type": "openalex_keyword",
                    "source_platform": "openalex",
                }
                for keyword in keywords
            ],
        )


async def _replace_openalex_topics(
    db: AsyncSession,
    *,
    paper_id: int,
    topics: tuple[NormalizedOpenAlexTopic, ...],
    now: datetime,
) -> None:
    await db.execute(
        delete(PaperTopic).where(
            PaperTopic.paper_id == paper_id,
            PaperTopic.source_platform == "openalex",
        )
    )
    for topic in topics:
        path = await upsert_taxonomy_path(
            db,
            domain=topic.domain,
            field=topic.field,
            subfield=topic.subfield,
            topic=topic.topic,
        )
        db.add(
            PaperTopic(
                paper_id=paper_id,
                taxonomy_node_id=path.topic_id,
                source_platform="openalex",
                score=topic.score,
                retrieved_at=now,
            )
        )


def _authors(value: object) -> tuple[NormalizedAuthor, ...]:
    if not isinstance(value, list):
        return ()
    result: list[NormalizedAuthor] = []
    for index, item in enumerate(value[:100]):
        if not isinstance(item, dict):
            continue
        author = item.get("author")
        if not isinstance(author, dict):
            continue
        display_name = _plain_string(author.get("display_name"), 500) or "Unknown author"
        affiliations: list[str] = []
        institutions = item.get("institutions")
        if isinstance(institutions, list):
            for institution in institutions:
                if isinstance(institution, dict):
                    name = _plain_string(institution.get("display_name"), 500)
                    if name:
                        affiliations.append(name)
        result.append(
            NormalizedAuthor(
                order=index,
                given_name=None,
                family_name=None,
                display_name=display_name,
                orcid=_plain_string(author.get("orcid"), 64),
                affiliation="; ".join(affiliations)[:500] or None,
            )
        )
    return tuple(result)


def _keywords(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            continue
        name = _plain_string(item.get("display_name"), 500)
        if name is None:
            continue
        normalized = _match_normalize(name)
        if normalized not in seen:
            seen.add(normalized)
            result.append(name)
    return tuple(result)


def _topics(value: object) -> tuple[NormalizedOpenAlexTopic, ...]:
    if not isinstance(value, list):
        return ()
    result: list[NormalizedOpenAlexTopic] = []
    for item in value[:3]:
        if not isinstance(item, dict):
            continue
        topic = item.get("topic")
        domain = item.get("domain")
        field = item.get("field")
        subfield = item.get("subfield")
        if not isinstance(topic, dict):
            continue
        if not isinstance(domain, dict):
            continue
        if not isinstance(field, dict):
            continue
        if not isinstance(subfield, dict):
            continue
        score = item.get("score")
        result.append(
            NormalizedOpenAlexTopic(
                domain=domain,
                field=field,
                subfield=subfield,
                topic=topic,
                score=float(score) if isinstance(score, int | float) else None,
            )
        )
    return tuple(result)


def _plain_string(value: object, maximum: int) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip()
    return normalized[:maximum] if normalized else None


def _storage_normalize(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip().casefold()


def _match_normalize(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip().casefold()


def _date_string(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def _source_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None
