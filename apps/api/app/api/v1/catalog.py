import hashlib
import json
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from app.adapters.base import CatalogJournal
from app.adapters.crossref import CrossrefClient, CrossrefError, normalize_issn
from app.adapters.openalex import OpenAlexClient, OpenAlexError, OpenAlexTopic
from app.dependencies.auth import CurrentAuthDep
from app.dependencies.database import DBSessionDep, RedisDep, SettingsDep
from app.repositories.taxonomy import upsert_taxonomy_path
from app.schemas.catalog import (
    JournalAliasResponse,
    JournalCatalogResponse,
    JournalSearchResponse,
    PlatformResponse,
    PlatformsResponse,
    TaxonomyNodeResponse,
    TopicCatalogResponse,
    TopicSearchResponse,
)
from app.security.rate_limit import enforce_rate_limit, opaque_rate_key

router = APIRouter(prefix="/catalog", tags=["catalog"])


def _journal_response(journal: CatalogJournal) -> JournalCatalogResponse:
    return JournalCatalogResponse(
        title=journal.title,
        publisher=journal.publisher,
        canonical_issn=journal.canonical_issn,
        issns=[
            JournalAliasResponse(issn=alias.issn, media_type=alias.media_type)
            for alias in journal.aliases
        ],
    )


@router.get("/platforms", response_model=PlatformsResponse)
async def platforms(_: CurrentAuthDep) -> PlatformsResponse:
    return PlatformsResponse(
        items=[
            PlatformResponse(id="crossref", label="Crossref"),
        ]
    )


@router.get("/journals", response_model=JournalSearchResponse)
async def search_journals(
    _: CurrentAuthDep,
    redis: RedisDep,
    settings: SettingsDep,
    q: Annotated[str, Query(min_length=2, max_length=100)],
    platform: Annotated[str | None, Query(pattern="^crossref$")] = None,
) -> JournalSearchResponse:
    del platform
    try:
        async with CrossrefClient(settings, redis) as client:
            try:
                normalized = normalize_issn(q)
            except ValueError:
                journals = await client.search_journals(q, rows=20)
            else:
                journals = (await client.get_journal(normalized),)
    except CrossrefError as exc:
        status_code = 503 if exc.code == "crossref_configuration" else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    return JournalSearchResponse(items=[_journal_response(journal) for journal in journals])


@router.get("/topics", response_model=TopicSearchResponse)
async def search_topics(
    request: Request,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
    q: Annotated[str, Query(min_length=2, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> TopicSearchResponse:
    client_ip = request.client.host if request.client is not None else "unknown"
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("topic:user", str(auth.user.id)),
        limit=30,
        window_seconds=60,
    )
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("topic:ip", client_ip),
        limit=60,
        window_seconds=60,
    )
    cache_digest = hashlib.sha256(f"{q.casefold()}:{limit}".encode()).hexdigest()
    cache_key = f"openalex:topic-search:{cache_digest}"
    cached = await redis.get(cache_key)
    topics: tuple[OpenAlexTopic, ...]
    if cached is not None:
        try:
            parsed = json.loads(cached)
            topics = tuple(
                OpenAlexTopic(
                    topic=item["topic"],
                    domain=item["domain"],
                    field=item["field"],
                    subfield=item["subfield"],
                )
                for item in parsed
            )
        except (KeyError, TypeError, json.JSONDecodeError):
            await redis.delete(cache_key)
            topics = await _fetch_topics(settings, redis, q=q, limit=limit)
    else:
        topics = await _fetch_topics(settings, redis, q=q, limit=limit)
    if cached is None:
        await redis.set(
            cache_key,
            json.dumps(
                [
                    {
                        "topic": topic.topic,
                        "domain": topic.domain,
                        "field": topic.field,
                        "subfield": topic.subfield,
                    }
                    for topic in topics
                ]
            ),
            ex=86400,
        )
    items: list[TopicCatalogResponse] = []
    for topic in topics:
        path = await upsert_taxonomy_path(
            db,
            domain=topic.domain,
            field=topic.field,
            subfield=topic.subfield,
            topic=topic.topic,
        )
        items.append(
            TopicCatalogResponse(
                domain=TaxonomyNodeResponse(
                    id=path.domain_id,
                    node_type="domain",
                    source_id=path.domain_source_id,
                    display_name=path.domain_name,
                ),
                field=TaxonomyNodeResponse(
                    id=path.field_id,
                    node_type="field",
                    source_id=path.field_source_id,
                    display_name=path.field_name,
                ),
                subfield=TaxonomyNodeResponse(
                    id=path.subfield_id,
                    node_type="subfield",
                    source_id=path.subfield_source_id,
                    display_name=path.subfield_name,
                ),
                topic=TaxonomyNodeResponse(
                    id=path.topic_id,
                    node_type="topic",
                    source_id=path.topic_source_id,
                    display_name=path.topic_name,
                ),
                path_label=(
                    f"{path.domain_name} · {path.field_name} · "
                    f"{path.subfield_name} · {path.topic_name}"
                ),
            )
        )
    await db.commit()
    return TopicSearchResponse(items=items)


async def _fetch_topics(
    settings: SettingsDep, redis: RedisDep, *, q: str, limit: int
) -> tuple[OpenAlexTopic, ...]:
    try:
        async with OpenAlexClient(settings, redis) as client:
            return await client.search_topics(q, limit=limit)
    except OpenAlexError as exc:
        status_code = 503 if exc.code == "openalex_configuration" else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
