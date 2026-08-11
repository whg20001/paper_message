import uuid
from typing import Literal, cast

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select

from app.adapters.base import CatalogJournal, JournalAlias
from app.adapters.crossref import CrossrefClient, CrossrefError, normalize_issn
from app.dependencies.auth import CurrentAuthDep, require_authenticated_csrf
from app.dependencies.database import DBSessionDep, RedisDep, SettingsDep
from app.models.journal import Journal, JournalISSN
from app.models.paper import Paper
from app.repositories.papers import build_paper_response
from app.repositories.subscriptions import (
    SubscriptionView,
    delete_subscription,
    get_owned_subscription_model,
    get_subscription,
    list_subscriptions,
    update_subscription,
)
from app.schemas.paper import PaperMatchResponse, PaperResponse
from app.schemas.subscription import (
    PreprintCategorySummary,
    PreprintSubscriptionCreate,
    PreprintSubscriptionPreviewRequest,
    PreprintSubscriptionPreviewResponse,
    PreviewSourceState,
    SubscriptionCreate,
    SubscriptionFilterResponse,
    SubscriptionListResponse,
    SubscriptionPreviewRequest,
    SubscriptionPreviewResponse,
    SubscriptionResponse,
    SubscriptionTaxonomyResponse,
    SubscriptionUpdate,
)
from app.security.rate_limit import enforce_rate_limit, opaque_rate_key
from app.services.matching import MatchFilterSpec
from app.services.preview import preview_preprint_subscription, preview_subscription
from app.services.watch import (
    JournalIdentityConflictError,
    create_configured_journal_subscription,
    create_configured_preprint_subscription,
)
from app.tasks.celery_app import celery_app

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])
FilterType = Literal["include_keyword", "exclude_keyword"]
TaxonomyNodeType = Literal["domain", "field", "subfield", "topic", "category"]
ConfigurationStatus = Literal["needs_filters", "ready"]
SyncState = Literal["syncing", "partial", "ready", "failed"]
SourcePlatform = Literal["crossref", "openalex", "arxiv"]
SourceState = Literal["syncing", "ready", "failed"]


def _response(view: SubscriptionView) -> SubscriptionResponse:
    return SubscriptionResponse(
        id=view.id,
        name=view.name,
        enabled=view.enabled,
        subscription_type=cast(Literal["journal", "preprint"], view.subscription_type),
        match_mode=cast(Literal["broad", "focused"], view.match_mode),
        source_platforms=view.source_platforms,
        journal_id=view.journal_id,
        journal_name=view.journal_name,
        canonical_issn=view.canonical_issn,
        issns=view.issns,
        source_watch_ids=view.source_watch_ids,
        filters=[
            SubscriptionFilterResponse(
                filter_type=cast(FilterType, item.filter_type),
                value=item.raw_value,
            )
            for item in view.filters
        ],
        taxonomy_nodes=[
            SubscriptionTaxonomyResponse(
                id=node.id,
                node_type=cast(TaxonomyNodeType, node.node_type),
                source_platform=cast(Literal["openalex", "arxiv"], node.source_platform),
                source_id=node.source_id,
                display_name=node.display_name,
            )
            for node in view.taxonomy_nodes
        ],
        timezone=view.timezone,
        daily_item_limit=view.daily_item_limit,
        filter_version=view.filter_version,
        configuration_status=cast(ConfigurationStatus, view.configuration_status),
        created_at=view.created_at,
        updated_at=view.updated_at,
    )


@router.post(
    "/preprints/preview",
    response_model=PreprintSubscriptionPreviewResponse,
)
async def preview_preprints(
    payload: PreprintSubscriptionPreviewRequest,
    request: Request,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> PreprintSubscriptionPreviewResponse:
    require_authenticated_csrf(request, auth, settings)
    client_ip = request.client.host if request.client is not None else "unknown"
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("preprint-preview:user", str(auth.user.id)),
        limit=30,
        window_seconds=60,
    )
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("preprint-preview:ip", client_ip),
        limit=60,
        window_seconds=60,
    )
    category_key = ",".join(sorted(code.casefold() for code in payload.category_codes))
    cold_marker = opaque_rate_key("preprint-preview:cold-marker", f"{auth.user.id}:{category_key}")
    if await redis.set(cold_marker, "1", ex=600, nx=True):
        try:
            await enforce_rate_limit(
                redis,
                key=opaque_rate_key("preprint-preview:cold", str(auth.user.id)),
                limit=5,
                window_seconds=600,
            )
        except HTTPException:
            await redis.delete(cold_marker)
            raise
    try:
        result = await preview_preprint_subscription(
            db,
            redis,
            category_codes=payload.category_codes,
            include_keywords=payload.include_keywords,
            exclude_keywords=payload.exclude_keywords,
            daily_item_limit=payload.daily_item_limit,
            settings=settings,
            match_mode=payload.match_mode,
        )
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return PreprintSubscriptionPreviewResponse(
        categories=[
            PreprintCategorySummary(
                code=category.code,
                display_name=category.display_name,
                group_name=category.group_name,
                archive_code=category.archive_code,
                path_label=category.path_label,
            )
            for category in result.categories
        ],
        sync_state=cast(SyncState, result.sync_state),
        source_states=[
            PreviewSourceState(
                platform=cast(SourcePlatform, source.platform),
                state=cast(SourceState, source.state),
                last_success_at=source.last_success_at,
                code=source.code,
            )
            for source in result.source_states
        ],
        retry_after_seconds=result.retry_after_seconds,
        is_complete=result.sync_state == "ready",
        candidate_count=result.candidate_count,
        match_count=len(result.matches),
        items=[
            PaperMatchResponse(
                paper=await _paper_response_for_preview(db, item.paper),
                score=item.score,
                reasons=list(item.reasons),
            )
            for item in result.matches
        ],
    )


@router.post(
    "/preprints",
    response_model=SubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_preprint(
    payload: PreprintSubscriptionCreate,
    request: Request,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> SubscriptionResponse:
    require_authenticated_csrf(request, auth, settings)
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("preprint-create:user", str(auth.user.id)),
        limit=20,
        window_seconds=60,
    )
    try:
        view = await create_configured_preprint_subscription(
            db,
            user_id=auth.user.id,
            name=payload.name,
            category_codes=payload.category_codes,
            include_keywords=payload.include_keywords,
            exclude_keywords=payload.exclude_keywords,
            timezone=payload.timezone,
            daily_item_limit=payload.daily_item_limit,
            settings=settings,
            match_mode=payload.match_mode,
        )
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    celery_app.send_task("subscription.match", args=[str(view.id)])
    for watch_id in view.source_watch_ids:
        celery_app.send_task("source.poll", args=[watch_id])
    return _response(view)


@router.post("/preview", response_model=SubscriptionPreviewResponse)
async def preview(
    payload: SubscriptionPreviewRequest,
    request: Request,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> SubscriptionPreviewResponse:
    require_authenticated_csrf(request, auth, settings)
    client_ip = request.client.host if request.client is not None else "unknown"
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("preview:user", str(auth.user.id)),
        limit=30,
        window_seconds=60,
    )
    await enforce_rate_limit(
        redis,
        key=opaque_rate_key("preview:ip", client_ip),
        limit=60,
        window_seconds=60,
    )
    try:
        normalized_issn = normalize_issn(payload.journal_issn)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    cold_marker = opaque_rate_key("preview:cold-marker", f"{auth.user.id}:{normalized_issn}")
    if await redis.set(cold_marker, "1", ex=600, nx=True):
        try:
            await enforce_rate_limit(
                redis,
                key=opaque_rate_key("preview:cold", str(auth.user.id)),
                limit=5,
                window_seconds=600,
            )
        except HTTPException:
            await redis.delete(cold_marker)
            raise
    journal = await _resolve_catalog_journal(
        db,
        redis,
        settings,
        issn=normalized_issn,
    )
    try:
        result = await preview_subscription(
            db,
            redis,
            journal=journal,
            spec=MatchFilterSpec(
                include_keywords=tuple(payload.include_keywords),
                exclude_keywords=tuple(payload.exclude_keywords),
                taxonomy_node_ids=tuple(payload.taxonomy_node_ids),
            ),
            daily_item_limit=payload.daily_item_limit,
            settings=settings,
        )
    except JournalIdentityConflictError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="Journal aliases require reconciliation"
        ) from exc
    return SubscriptionPreviewResponse(
        journal_id=result.journal_id,
        journal_name=result.journal_name,
        canonical_issn=result.canonical_issn,
        issns=list(result.issns),
        sync_state=cast(SyncState, result.sync_state),
        source_states=[
            PreviewSourceState(
                platform=cast(SourcePlatform, source.platform),
                state=cast(SourceState, source.state),
                last_success_at=source.last_success_at,
                code=source.code,
            )
            for source in result.source_states
        ],
        retry_after_seconds=result.retry_after_seconds,
        is_complete=result.sync_state == "ready",
        candidate_count=result.candidate_count,
        match_count=len(result.matches),
        items=[
            PaperMatchResponse(
                paper=await _paper_response_for_preview(db, item.paper),
                score=item.score,
                reasons=list(item.reasons),
            )
            for item in result.matches
        ],
    )


@router.post("", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
async def create(
    payload: SubscriptionCreate,
    request: Request,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> SubscriptionResponse:
    require_authenticated_csrf(request, auth, settings)
    try:
        normalized_issn = normalize_issn(payload.journal_issn)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    journal = await _resolve_catalog_journal(db, redis, settings, issn=normalized_issn)
    try:
        view = await create_configured_journal_subscription(
            db,
            user_id=auth.user.id,
            name=payload.name,
            journal=journal,
            include_keywords=payload.include_keywords,
            exclude_keywords=payload.exclude_keywords,
            taxonomy_node_ids=payload.taxonomy_node_ids,
            timezone=payload.timezone,
            daily_item_limit=payload.daily_item_limit,
            settings=settings,
        )
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except JournalIdentityConflictError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="Journal aliases require reconciliation"
        ) from exc
    celery_app.send_task("subscription.match", args=[str(view.id)])
    for watch_id in view.source_watch_ids:
        celery_app.send_task("source.poll", args=[watch_id])
    return _response(view)


@router.get("", response_model=SubscriptionListResponse)
async def list_all(
    auth: CurrentAuthDep,
    db: DBSessionDep,
) -> SubscriptionListResponse:
    items = await list_subscriptions(db, user_id=auth.user.id)
    return SubscriptionListResponse(items=[_response(item) for item in items])


@router.get("/{subscription_id}", response_model=SubscriptionResponse)
async def detail(
    subscription_id: uuid.UUID,
    auth: CurrentAuthDep,
    db: DBSessionDep,
) -> SubscriptionResponse:
    view = await get_subscription(db, subscription_id=subscription_id, user_id=auth.user.id)
    if view is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return _response(view)


@router.patch("/{subscription_id}", response_model=SubscriptionResponse)
async def update(
    subscription_id: uuid.UUID,
    payload: SubscriptionUpdate,
    request: Request,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    settings: SettingsDep,
) -> SubscriptionResponse:
    require_authenticated_csrf(request, auth, settings)
    subscription = await get_owned_subscription_model(
        db, subscription_id=subscription_id, user_id=auth.user.id
    )
    if subscription is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    try:
        changed = await update_subscription(
            db,
            subscription=subscription,
            name=payload.name,
            enabled=payload.enabled,
            include_keywords=payload.include_keywords,
            exclude_keywords=payload.exclude_keywords,
            taxonomy_node_ids=payload.taxonomy_node_ids,
            timezone=payload.timezone,
            daily_item_limit=payload.daily_item_limit,
            match_mode=payload.match_mode,
        )
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    if changed:
        celery_app.send_task("subscription.match", args=[str(subscription.id)])
    view = await get_subscription(db, subscription_id=subscription_id, user_id=auth.user.id)
    if view is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return _response(view)


@router.delete("/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove(
    subscription_id: uuid.UUID,
    request: Request,
    response: Response,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    settings: SettingsDep,
) -> Response:
    require_authenticated_csrf(request, auth, settings)
    subscription = await get_owned_subscription_model(
        db, subscription_id=subscription_id, user_id=auth.user.id
    )
    if subscription is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    await delete_subscription(db, subscription=subscription)
    await db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


async def _resolve_catalog_journal(
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
    *,
    issn: str,
) -> CatalogJournal:
    existing = await db.scalar(
        select(Journal)
        .join(JournalISSN, JournalISSN.journal_id == Journal.id)
        .where(JournalISSN.issn == issn)
    )
    if existing is not None:
        aliases = list(
            (
                await db.scalars(
                    select(JournalISSN)
                    .where(JournalISSN.journal_id == existing.id)
                    .order_by(JournalISSN.issn)
                )
            ).all()
        )
        return CatalogJournal(
            title=existing.display_name,
            publisher=existing.publisher,
            canonical_issn=existing.canonical_issn,
            aliases=tuple(
                JournalAlias(issn=alias.issn, media_type=alias.media_type) for alias in aliases
            ),
        )
    try:
        async with CrossrefClient(settings, redis) as client:
            return await client.get_journal(issn)
    except CrossrefError as exc:
        status_code = 503 if exc.code == "crossref_configuration" else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc


async def _paper_response_for_preview(db: DBSessionDep, paper: object) -> PaperResponse:
    if not isinstance(paper, Paper):
        raise RuntimeError("Preview match contains an invalid paper")
    return await build_paper_response(db, paper)
