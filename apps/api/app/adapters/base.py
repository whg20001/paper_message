from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class JournalAlias:
    issn: str
    media_type: str


@dataclass(frozen=True, slots=True)
class CatalogJournal:
    title: str
    publisher: str | None
    canonical_issn: str
    aliases: tuple[JournalAlias, ...]


@dataclass(frozen=True, slots=True)
class RawPaper:
    source_record_id: str
    metadata: dict[str, Any]


@dataclass(frozen=True, slots=True)
class SourceItemFailure:
    source_record_id: str | None
    error_code: str
    message: str


@dataclass(frozen=True, slots=True)
class SourcePage:
    items: tuple[RawPaper, ...]
    failures: tuple[SourceItemFailure, ...]
    next_cursor: str | None
    item_count: int
    retrieved_at: datetime
