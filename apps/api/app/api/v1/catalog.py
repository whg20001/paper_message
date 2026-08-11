import hashlib
import json
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.adapters.base import CatalogJournal
from app.adapters.crossref import CrossrefClient, CrossrefError, normalize_issn
from app.adapters.openalex import OpenAlexClient, OpenAlexError, OpenAlexTopic
from app.dependencies.auth import CurrentAuthDep
from app.dependencies.database import DBSessionDep, RedisDep, SettingsDep
from app.repositories.taxonomy import upsert_taxonomy_path
from app.schemas.catalog import (
    ArxivCategoryCatalogResponse,
    ArxivCategoryResponse,
    ArxivRecommendedCategoryResponse,
    ArxivTopicSuggestionItemResponse,
    ArxivTopicSuggestionRequest,
    ArxivTopicSuggestionResponse,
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
from app.services.arxiv_catalog import CATALOG_VERSION, search_arxiv_categories
from app.services.arxiv_topic_recommendations import (
    AMBIGUOUS_ACRONYM_WARNING,
    RECOMMENDATION_VERSION,
    search_topic_suggestions,
)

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


@router.get("/arxiv-categories", response_model=ArxivCategoryCatalogResponse)
async def arxiv_categories(
    _: CurrentAuthDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
) -> ArxivCategoryCatalogResponse:
    return ArxivCategoryCatalogResponse(
        catalog_version=CATALOG_VERSION,
        items=[
            ArxivCategoryResponse(
                code=category.code,
                display_name=category.display_name,
                group_code=category.group_code,
                group_name=category.group_name,
                archive_code=category.archive_code,
                path_label=category.path_label,
                active=category.active,
            )
            for category in search_arxiv_categories(q, limit=limit)
        ],
    )


@router.post(
    "/arxiv-topic-suggestions",
    response_model=ArxivTopicSuggestionResponse,
)
async def arxiv_topic_suggestions(
    payload: ArxivTopicSuggestionRequest,
    request: Request,
    response: Response,
    auth: CurrentAuthDep,
    redis: RedisDep,
) -> ArxivTopicSuggestionResponse:
    client_ip = request.client.host if request.client is not None else "unknown"
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("arxiv-topic:user", str(auth.user.id)),
        limit=60,
        window_seconds=60,
    )
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("arxiv-topic:ip", client_ip),
        limit=120,
        window_seconds=60,
    )
    response.headers["Cache-Control"] = "no-store"
    result = search_topic_suggestions(payload.query, limit=payload.limit)
    return ArxivTopicSuggestionResponse(
        recommendation_version=RECOMMENDATION_VERSION,
        category_catalog_version=CATALOG_VERSION,
        items=[
            ArxivTopicSuggestionItemResponse(
                topic_id=item.profile.topic_id,
                display_name_en=item.profile.display_name_en,
                display_name_zh=item.profile.display_name_zh,
                score=item.score,
                match_kind=item.match_kind,
                matched_aliases=list(item.matched_aliases),
                ambiguous_acronym=item.ambiguous_acronym,
                warning=(AMBIGUOUS_ACRONYM_WARNING if item.ambiguous_acronym else None),
                categories=[
                    ArxivRecommendedCategoryResponse(
                        code=recommendation.category.code,
                        display_name=recommendation.category.display_name,
                        group_code=recommendation.category.group_code,
                        group_name=recommendation.category.group_name,
                        archive_code=recommendation.category.archive_code,
                        path_label=recommendation.category.path_label,
                        active=recommendation.category.active,
                        reason_zh=recommendation.reason_zh,
                        reason_en=recommendation.reason_en,
                    )
                    for recommendation in item.profile.categories
                ],
                suggested_include_keywords=list(item.profile.suggested_include_keywords),
            )
            for item in result.items
        ],
        direct_categories=[
            ArxivCategoryResponse(
                code=category.code,
                display_name=category.display_name,
                group_code=category.group_code,
                group_name=category.group_name,
                archive_code=category.archive_code,
                path_label=category.path_label,
                active=category.active,
            )
            for category in result.direct_categories
        ],
    )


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
