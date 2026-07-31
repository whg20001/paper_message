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
