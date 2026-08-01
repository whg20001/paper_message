import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.adapters.crossref import normalize_doi
from app.dependencies.auth import CurrentAuthDep
from app.dependencies.database import DBSessionDep
from app.repositories.papers import get_subscription_feed, get_visible_paper
from app.schemas.paper import FeedResponse, PaperResponse

router = APIRouter(tags=["papers"])


@router.get("/subscriptions/{subscription_id}/records", response_model=FeedResponse)
@router.get("/subscriptions/{subscription_id}/feed", response_model=FeedResponse, deprecated=True)
async def feed(
    subscription_id: uuid.UUID,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FeedResponse:
    result = await get_subscription_feed(
        db,
        subscription_id=subscription_id,
        user_id=auth.user.id,
        limit=limit,
        offset=offset,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return FeedResponse(total=result.total, limit=limit, offset=offset, items=result.papers)


@router.get("/papers/by-doi/{doi:path}", response_model=PaperResponse)
async def by_doi(
    doi: str,
    auth: CurrentAuthDep,
    db: DBSessionDep,
) -> PaperResponse:
    try:
        normalized = normalize_doi(doi)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Paper not found") from exc
    paper = await get_visible_paper(db, doi=normalized, user_id=auth.user.id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")
    return paper


@router.get("/papers/{paper_id}", response_model=PaperResponse)
async def detail(
    paper_id: int,
    auth: CurrentAuthDep,
    db: DBSessionDep,
) -> PaperResponse:
    paper = await get_visible_paper(db, paper_id=paper_id, user_id=auth.user.id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")
    return paper
