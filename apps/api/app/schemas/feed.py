import uuid
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel

from app.schemas.paper import PaperResponse, PaperRevisionResponse


class FeedSubscriptionMatchResponse(BaseModel):
    subscription_id: uuid.UUID
    subscription_name: str
    score: int
    reasons: list[dict[str, Any]]


class MaterializedFeedItemResponse(BaseModel):
    paper: PaperResponse
    selected_revision: PaperRevisionResponse | None
    matches: list[FeedSubscriptionMatchResponse]


class MaterializedFeedResponse(BaseModel):
    status: Literal["building", "partial", "ready", "failed"]
    feed_dates: list[date]
    retry_after_seconds: int | None
    items: list[MaterializedFeedItemResponse]
