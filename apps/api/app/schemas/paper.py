from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuthorResponse(BaseModel):
    order: int
    display_name: str
    orcid: str | None
    affiliation: str | None
    source_platform: str


class KeywordResponse(BaseModel):
    value: str
    keyword_type: str
    source_platform: str


class TopicEvidenceResponse(BaseModel):
    topic_id: int
    topic_name: str
    topic_source_id: str
    subfield_name: str
    field_name: str
    domain_name: str
    score: float | None
    source_platform: str


class SourceEvidenceResponse(BaseModel):
    platform: str
    source_record_id: str
    source_url: str
    source_created_at: datetime | None
    source_updated_at: datetime | None
    retrieved_at: datetime


class PaperResponse(BaseModel):
    id: int
    doi: str | None
    title: str
    container_title: str | None
    work_type: str | None
    issued_date: str | None
    published_date: str | None
    published_online_date: str | None
    published_print_date: str | None
    volume: str | None
    issue: str | None
    pages: str | None
    article_number: str | None
    official_url: str
    authors: list[AuthorResponse]
    subjects: list[str]
    keywords: list[KeywordResponse]
    topics: list[TopicEvidenceResponse]
    sources: list[SourceEvidenceResponse]
    last_verified_at: datetime


class PaperMatchResponse(BaseModel):
    paper: PaperResponse
    score: int
    reasons: list[dict[str, Any]]


class FeedResponse(BaseModel):
    materialized: bool = False
    label: str = "当前期刊记录"
    total: int
    limit: int
    offset: int
    items: list[PaperResponse]
