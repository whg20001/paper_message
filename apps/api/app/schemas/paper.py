from datetime import datetime

from pydantic import BaseModel


class AuthorResponse(BaseModel):
    order: int
    display_name: str
    orcid: str | None
    affiliation: str | None


class SourceEvidenceResponse(BaseModel):
    platform: str
    source_record_id: str
    retrieved_at: datetime


class PaperResponse(BaseModel):
    id: int
    doi: str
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
    sources: list[SourceEvidenceResponse]
    last_verified_at: datetime


class FeedResponse(BaseModel):
    materialized: bool = False
    label: str = "当前期刊记录"
    total: int
    limit: int
    offset: int
    items: list[PaperResponse]
