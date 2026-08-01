from typing import Literal

from pydantic import BaseModel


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
