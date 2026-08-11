from typing import Literal

from pydantic import BaseModel, Field, field_validator


class PlatformResponse(BaseModel):
    id: Literal["crossref"]
    label: str


class PlatformsResponse(BaseModel):
    items: list[PlatformResponse]


class JournalAliasResponse(BaseModel):
    issn: str
    media_type: Literal["print", "electronic", "unknown"]


class JournalCatalogResponse(BaseModel):
    title: str
    publisher: str | None
    canonical_issn: str
    issns: list[JournalAliasResponse]


class JournalSearchResponse(BaseModel):
    items: list[JournalCatalogResponse]


class TaxonomyNodeResponse(BaseModel):
    id: int
    node_type: Literal["domain", "field", "subfield", "topic"]
    source_id: str
    display_name: str


class TopicCatalogResponse(BaseModel):
    domain: TaxonomyNodeResponse
    field: TaxonomyNodeResponse
    subfield: TaxonomyNodeResponse
    topic: TaxonomyNodeResponse
    path_label: str


class TopicSearchResponse(BaseModel):
    items: list[TopicCatalogResponse]


class ArxivCategoryResponse(BaseModel):
    code: str
    display_name: str
    group_code: str
    group_name: str
    archive_code: str | None
    path_label: str
    active: bool


class ArxivCategoryCatalogResponse(BaseModel):
    catalog_version: str
    items: list[ArxivCategoryResponse]


class ArxivTopicSuggestionRequest(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=10, ge=1, le=20)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ArxivRecommendedCategoryResponse(ArxivCategoryResponse):
    reason_zh: str
    reason_en: str


class ArxivTopicSuggestionItemResponse(BaseModel):
    topic_id: str
    display_name_en: str
    display_name_zh: str
    score: Literal[40, 60, 70, 85, 100]
    match_kind: Literal["exact", "prefix", "tokens", "substring", "typo", "featured"]
    matched_aliases: list[str]
    ambiguous_acronym: bool
    warning: str | None
    categories: list[ArxivRecommendedCategoryResponse]
    suggested_include_keywords: list[str]


class ArxivTopicSuggestionResponse(BaseModel):
    recommendation_version: str
    category_catalog_version: str
    items: list[ArxivTopicSuggestionItemResponse]
    direct_categories: list[ArxivCategoryResponse]
