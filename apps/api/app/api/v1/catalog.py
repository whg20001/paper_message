from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.adapters.base import CatalogJournal
from app.adapters.crossref import CrossrefClient, CrossrefError, normalize_issn
from app.dependencies.auth import CurrentAuthDep
from app.dependencies.database import RedisDep, SettingsDep
from app.schemas.catalog import (
    JournalAliasResponse,
    JournalCatalogResponse,
    JournalSearchResponse,
    PlatformResponse,
    PlatformsResponse,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])


def _journal_response(journal: CatalogJournal) -> JournalCatalogResponse:
    return JournalCatalogResponse(
        title=journal.title,
        publisher=journal.publisher,
        canonical_issn=journal.canonical_issn,
        issns=[
            JournalAliasResponse(issn=alias.issn, media_type=alias.media_type)
            for alias in journal.aliases
        ],
    )


@router.get("/platforms", response_model=PlatformsResponse)
async def platforms(_: CurrentAuthDep) -> PlatformsResponse:
    return PlatformsResponse(items=[PlatformResponse(id="crossref", label="Crossref")])


@router.get("/journals", response_model=JournalSearchResponse)
async def search_journals(
    _: CurrentAuthDep,
    redis: RedisDep,
    settings: SettingsDep,
    q: Annotated[str, Query(min_length=2, max_length=100)],
    platform: Annotated[str, Query(pattern="^crossref$")],
) -> JournalSearchResponse:
    del platform
    try:
        async with CrossrefClient(settings, redis) as client:
            try:
                normalized = normalize_issn(q)
            except ValueError:
                journals = await client.search_journals(q, rows=20)
            else:
                journals = (await client.get_journal(normalized),)
    except CrossrefError as exc:
        status_code = 503 if exc.code == "crossref_configuration" else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    return JournalSearchResponse(items=[_journal_response(journal) for journal in journals])
