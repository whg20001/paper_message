import uuid
from datetime import date
from typing import Literal, cast

from fastapi import APIRouter, HTTPException, Response, status

from app.dependencies.auth import CurrentAuthDep
from app.dependencies.database import DBSessionDep
from app.repositories.feeds import AggregateFeedView, get_aggregate_feed
from app.repositories.papers import build_paper_response
from app.repositories.subscriptions import get_owned_subscription_model
from app.schemas.feed import MaterializedFeedItemResponse, MaterializedFeedResponse
from app.schemas.paper import PaperRevisionResponse
from app.services.feeds import ensure_user_latest_feeds, historical_feed_exists
from app.tasks.celery_app import celery_app

router = APIRouter(prefix="/feeds", tags=["feeds"])
FeedStatus = Literal["building", "partial", "ready", "failed"]


@router.get("/latest", response_model=MaterializedFeedResponse)
async def latest(
    response: Response,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    subscription_id: uuid.UUID | None = None,
) -> MaterializedFeedResponse:
    await _require_owned_subscription(db, auth.user.id, subscription_id)
    subscription_ids = await ensure_user_latest_feeds(
        db,
        user_id=auth.user.id,
        subscription_id=subscription_id,
    )
    await db.commit()
    for refresh_subscription_id in subscription_ids:
        celery_app.send_task("subscription.match", args=[str(refresh_subscription_id)])
    view = await get_aggregate_feed(
        db,
        user_id=auth.user.id,
        feed_date=None,
        subscription_id=subscription_id,
    )
    if view is None:
        return MaterializedFeedResponse(
            status="ready",
            feed_dates=[],
            retry_after_seconds=None,
            items=[],
        )
    if view.status in {"building", "partial"}:
        response.status_code = status.HTTP_202_ACCEPTED
    return await _response(db, view)


@router.get("/{feed_date}", response_model=MaterializedFeedResponse)
async def history(
    feed_date: date,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    subscription_id: uuid.UUID | None = None,
) -> MaterializedFeedResponse:
    await _require_owned_subscription(db, auth.user.id, subscription_id)
    if not await historical_feed_exists(
        db,
        user_id=auth.user.id,
        feed_date=feed_date,
        subscription_id=subscription_id,
    ):
        raise HTTPException(status_code=404, detail="Feed not found")
    view = await get_aggregate_feed(
        db,
        user_id=auth.user.id,
        feed_date=feed_date,
        subscription_id=subscription_id,
    )
    if view is None:
        raise HTTPException(status_code=404, detail="Feed not found")
    return await _response(db, view)


async def _require_owned_subscription(
    db: DBSessionDep,
    user_id: uuid.UUID,
    subscription_id: uuid.UUID | None,
) -> None:
    if subscription_id is None:
        return
    subscription = await get_owned_subscription_model(
        db,
        subscription_id=subscription_id,
        user_id=user_id,
    )
    if subscription is None:
        raise HTTPException(status_code=404, detail="Subscription not found")


async def _response(db: DBSessionDep, view: AggregateFeedView) -> MaterializedFeedResponse:
    return MaterializedFeedResponse(
        status=cast(FeedStatus, view.status),
        feed_dates=list(view.feed_dates),
        retry_after_seconds=3 if view.status in {"building", "partial"} else None,
        items=[
            MaterializedFeedItemResponse(
                paper=await build_paper_response(db, entry.paper),
                selected_revision=(
                    PaperRevisionResponse(
                        id=entry.selected_revision.id,
                        version_number=entry.selected_revision.version_number,
                        version_label=entry.selected_revision.version_label,
                        submitted_at=entry.selected_revision.submitted_at,
                    )
                    if entry.selected_revision is not None
                    else None
                ),
                matches=entry.matches,
            )
            for entry in view.papers
        ],
    )
