import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SubscriptionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    source_platform: Literal["crossref"]
    journal_issn: str = Field(min_length=8, max_length=9)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Subscription name is required")
        return normalized


class SubscriptionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    enabled: bool | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Subscription name is required")
        return normalized


class SubscriptionResponse(BaseModel):
    id: uuid.UUID
    name: str
    enabled: bool
    source_platform: Literal["crossref"]
    journal_id: int
    journal_name: str
    canonical_issn: str
    issns: list[str]
    source_watch_id: int
    created_at: datetime
    updated_at: datetime


class SubscriptionListResponse(BaseModel):
    items: list[SubscriptionResponse]
