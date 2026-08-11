import uuid
from datetime import datetime
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.paper import PaperMatchResponse
from app.services.matching import normalize_match_text


class SubscriptionConfig(BaseModel):
    journal_issn: str = Field(min_length=8, max_length=9)
    include_keywords: list[str] = Field(default_factory=list, max_length=20)
    exclude_keywords: list[str] = Field(default_factory=list, max_length=20)
    taxonomy_node_ids: list[int] = Field(min_length=1, max_length=10)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    daily_item_limit: int = Field(default=20, ge=1, le=50)

    @field_validator("include_keywords", "exclude_keywords")
    @classmethod
    def validate_keywords(cls, values: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for value in values:
            cleaned = value.strip()
            if not 1 <= len(cleaned) <= 100:
                raise ValueError("Each keyword must contain 1 to 100 characters")
            normalized = normalize_match_text(cleaned)
            if normalized in seen:
                raise ValueError("Keyword values must be unique after normalization")
            seen.add(normalized)
            result.append(cleaned)
        return result

    @field_validator("taxonomy_node_ids")
    @classmethod
    def unique_taxonomy_nodes(cls, values: list[int]) -> list[int]:
        if any(value <= 0 for value in values):
            raise ValueError("Taxonomy node IDs must be positive")
        if len(set(values)) != len(values):
            raise ValueError("Taxonomy node IDs must be unique")
        return values

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Timezone must be a valid IANA name") from exc
        return value


class SubscriptionPreviewRequest(SubscriptionConfig):
    pass


class PreprintSubscriptionConfig(BaseModel):
    category_codes: list[str] = Field(min_length=1, max_length=10)
    match_mode: Literal["broad", "focused"] = "broad"
    include_keywords: list[str] = Field(default_factory=list, max_length=20)
    exclude_keywords: list[str] = Field(default_factory=list, max_length=20)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    daily_item_limit: int = Field(default=20, ge=1, le=50)

    @field_validator("category_codes")
    @classmethod
    def validate_category_codes(cls, values: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for value in values:
            cleaned = value.strip()
            if not 1 <= len(cleaned) <= 32:
                raise ValueError("Each arXiv category code must contain 1 to 32 characters")
            normalized = cleaned.casefold()
            if normalized in seen:
                raise ValueError("arXiv category codes must be unique")
            seen.add(normalized)
            result.append(cleaned)
        return result

    @field_validator("include_keywords", "exclude_keywords")
    @classmethod
    def validate_keywords(cls, values: list[str]) -> list[str]:
        return SubscriptionConfig.validate_keywords(values)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return SubscriptionConfig.validate_timezone(value)

    @model_validator(mode="after")
    def validate_match_mode(self) -> Self:
        if self.match_mode == "focused" and not self.include_keywords:
            raise ValueError("Focused matching requires at least one include keyword")
        return self


class PreprintSubscriptionPreviewRequest(PreprintSubscriptionConfig):
    pass


class PreprintSubscriptionCreate(PreprintSubscriptionConfig):
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Subscription name is required")
        return normalized


class SubscriptionCreate(SubscriptionConfig):
    name: str = Field(min_length=1, max_length=200)
    source_platform: Literal["crossref"] | None = None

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
    match_mode: Literal["broad", "focused"] | None = None
    include_keywords: list[str] | None = Field(default=None, max_length=20)
    exclude_keywords: list[str] | None = Field(default=None, max_length=20)
    taxonomy_node_ids: list[int] | None = Field(default=None, min_length=1, max_length=10)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    daily_item_limit: int | None = Field(default=None, ge=1, le=50)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Subscription name is required")
        return normalized

    @model_validator(mode="after")
    def validate_optional_configuration(self) -> Self:
        if self.include_keywords is not None:
            self.include_keywords = SubscriptionConfig.validate_keywords(self.include_keywords)
        if self.exclude_keywords is not None:
            self.exclude_keywords = SubscriptionConfig.validate_keywords(self.exclude_keywords)
        if self.taxonomy_node_ids is not None:
            self.taxonomy_node_ids = SubscriptionConfig.unique_taxonomy_nodes(
                self.taxonomy_node_ids
            )
        if self.timezone is not None:
            self.timezone = SubscriptionConfig.validate_timezone(self.timezone)
        if self.match_mode == "focused" and self.include_keywords == []:
            raise ValueError("Focused matching requires at least one include keyword")
        return self


class SubscriptionFilterResponse(BaseModel):
    filter_type: Literal["include_keyword", "exclude_keyword"]
    value: str


class SubscriptionTaxonomyResponse(BaseModel):
    id: int
    node_type: Literal["domain", "field", "subfield", "topic", "category"]
    source_platform: Literal["openalex", "arxiv"]
    source_id: str
    display_name: str


class SubscriptionResponse(BaseModel):
    id: uuid.UUID
    name: str
    enabled: bool
    subscription_type: Literal["journal", "preprint"]
    match_mode: Literal["broad", "focused"]
    source_platforms: list[str]
    journal_id: int | None
    journal_name: str | None
    canonical_issn: str | None
    issns: list[str] | None
    source_watch_ids: list[int]
    filters: list[SubscriptionFilterResponse]
    taxonomy_nodes: list[SubscriptionTaxonomyResponse]
    timezone: str
    daily_item_limit: int
    filter_version: int
    configuration_status: Literal["needs_filters", "ready"]
    created_at: datetime
    updated_at: datetime


class SubscriptionListResponse(BaseModel):
    items: list[SubscriptionResponse]


class PreviewSourceState(BaseModel):
    platform: Literal["crossref", "openalex", "arxiv"]
    state: Literal["syncing", "ready", "failed"]
    last_success_at: datetime | None
    code: str | None


class PreprintCategorySummary(BaseModel):
    code: str
    display_name: str
    group_name: str
    archive_code: str | None
    path_label: str


class PreprintSubscriptionPreviewResponse(BaseModel):
    categories: list[PreprintCategorySummary]
    sync_state: Literal["syncing", "partial", "ready", "failed"]
    source_states: list[PreviewSourceState]
    retry_after_seconds: int | None
    is_complete: bool
    candidate_count: int
    match_count: int
    items: list[PaperMatchResponse]


class SubscriptionPreviewResponse(BaseModel):
    journal_id: int
    journal_name: str
    canonical_issn: str
    issns: list[str]
    sync_state: Literal["syncing", "partial", "ready", "failed"]
    source_states: list[PreviewSourceState]
    retry_after_seconds: int | None
    is_complete: bool
    candidate_count: int
    match_count: int
    items: list[PaperMatchResponse]
