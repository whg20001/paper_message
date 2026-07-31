import uuid

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.adapters.crossref import CrossrefClient, CrossrefError, normalize_issn
from app.dependencies.auth import CurrentAuthDep, require_authenticated_csrf
from app.dependencies.database import DBSessionDep, RedisDep, SettingsDep
from app.repositories.subscriptions import (
    SubscriptionView,
    delete_subscription,
    get_owned_subscription_model,
    get_subscription,
    list_subscriptions,
    update_subscription,
)
from app.schemas.subscription import (
    SubscriptionCreate,
    SubscriptionListResponse,
    SubscriptionResponse,
    SubscriptionUpdate,
)
from app.services.watch import JournalIdentityConflictError, create_journal_subscription

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


def _response(view: SubscriptionView) -> SubscriptionResponse:
    return SubscriptionResponse(
        id=view.id,
        name=view.name,
        enabled=view.enabled,
        source_platform="crossref",
        journal_id=view.journal_id,
        journal_name=view.journal_name,
        canonical_issn=view.canonical_issn,
        issns=view.issns,
        source_watch_id=view.source_watch_id,
        created_at=view.created_at,
        updated_at=view.updated_at,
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
    try:
        async with CrossrefClient(settings, redis) as client:
            journal = await client.get_journal(normalized_issn)
        view = await create_journal_subscription(
            db,
            user_id=auth.user.id,
            name=payload.name,
            journal=journal,
            settings=settings,
        )
    except JournalIdentityConflictError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="Journal aliases require reconciliation"
        ) from exc
    except CrossrefError as exc:
        await db.rollback()
        status_code = 503 if exc.code == "crossref_configuration" else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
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
    await update_subscription(
        db,
        subscription=subscription,
        name=payload.name,
        enabled=payload.enabled,
    )
    await db.commit()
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
