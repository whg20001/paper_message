from dataclasses import dataclass

from sqlalchemy import delete, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feed import FeedItem
from app.models.paper import Paper, PaperAuthor, PaperKeyword, PaperSourceRecord
from app.models.paper_identity import PaperIdAlias, PaperIdentifier
from app.models.subscription_match import SubscriptionMatch
from app.models.taxonomy import PaperTopic
from app.repositories.relations import redirect_merged_paper_relations


@dataclass(frozen=True, slots=True)
class PaperIdentityResolution:
    paper_id: int | None
    merged_from: int | None = None


async def resolve_paper_alias(db: AsyncSession, paper_id: int) -> int:
    canonical = await db.scalar(
        select(PaperIdAlias.canonical_paper_id).where(PaperIdAlias.old_paper_id == paper_id)
    )
    return int(canonical) if canonical is not None else paper_id


async def resolve_paper_identity(
    db: AsyncSession,
    *,
    source_platform: str,
    source_record_id: str,
    doi: str | None,
) -> PaperIdentityResolution:
    lock_values = [f"{source_platform}:{source_record_id}"]
    if doi is not None:
        lock_values.append(f"doi:{doi}")
    for value in sorted(lock_values):
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:identity, 0))"),
            {"identity": value},
        )

    source_paper_id = await db.scalar(
        select(PaperIdentifier.paper_id).where(
            PaperIdentifier.scheme == source_platform,
            PaperIdentifier.normalized_value == source_record_id,
        )
    )
    if source_paper_id is None:
        source_paper_id = await db.scalar(
            select(PaperSourceRecord.paper_id).where(
                PaperSourceRecord.source_platform == source_platform,
                PaperSourceRecord.source_record_id == source_record_id,
            )
        )
    doi_paper_id = None
    if doi is not None:
        doi_paper_id = await db.scalar(select(Paper.id).where(Paper.doi == doi))
        if doi_paper_id is None:
            doi_paper_id = await db.scalar(
                select(PaperIdentifier.paper_id).where(
                    PaperIdentifier.scheme == "doi",
                    PaperIdentifier.normalized_value == doi,
                )
            )

    if source_paper_id is None:
        return PaperIdentityResolution(
            paper_id=int(doi_paper_id) if doi_paper_id is not None else None
        )
    if doi_paper_id is None or int(source_paper_id) == int(doi_paper_id):
        return PaperIdentityResolution(paper_id=int(source_paper_id))

    survivor_id = int(doi_paper_id)
    loser_id = int(source_paper_id)
    await merge_papers(db, survivor_id=survivor_id, loser_id=loser_id)
    return PaperIdentityResolution(paper_id=survivor_id, merged_from=loser_id)


async def add_paper_identifier(
    db: AsyncSession,
    *,
    paper_id: int,
    scheme: str,
    normalized_value: str,
    source_platform: str,
) -> None:
    await db.execute(
        insert(PaperIdentifier)
        .values(
            paper_id=paper_id,
            scheme=scheme,
            normalized_value=normalized_value,
            source_platform=source_platform,
        )
        .on_conflict_do_update(
            constraint="uq_paper_identifier_identity",
            set_={"paper_id": paper_id, "source_platform": source_platform},
        )
    )


async def merge_papers(db: AsyncSession, *, survivor_id: int, loser_id: int) -> None:
    if survivor_id == loser_id:
        return
    survivor = await db.get(Paper, survivor_id)
    loser = await db.get(Paper, loser_id)
    if survivor is None or loser is None:
        raise ValueError("Paper identity changed during merge")

    survivor_identifiers = set(
        (
            await db.execute(
                select(PaperIdentifier.scheme, PaperIdentifier.normalized_value).where(
                    PaperIdentifier.paper_id == survivor_id
                )
            )
        ).tuples()
    )
    loser_identifiers = list(
        (
            await db.scalars(select(PaperIdentifier).where(PaperIdentifier.paper_id == loser_id))
        ).all()
    )
    for identifier in loser_identifiers:
        if (identifier.scheme, identifier.normalized_value) in survivor_identifiers:
            await db.delete(identifier)
        else:
            identifier.paper_id = survivor_id
    await db.execute(
        update(PaperSourceRecord)
        .where(PaperSourceRecord.paper_id == loser_id)
        .values(paper_id=survivor_id)
    )

    for model in (PaperAuthor, PaperKeyword, PaperTopic):
        await _move_source_evidence(db, model=model, survivor_id=survivor_id, loser_id=loser_id)

    survivor_match_keys = set(
        (
            await db.execute(
                select(
                    SubscriptionMatch.subscription_id,
                    SubscriptionMatch.filter_version,
                    SubscriptionMatch.classifier_version,
                ).where(SubscriptionMatch.paper_id == survivor_id)
            )
        ).tuples()
    )
    loser_matches = list(
        (
            await db.scalars(
                select(SubscriptionMatch).where(SubscriptionMatch.paper_id == loser_id)
            )
        ).all()
    )
    for match in loser_matches:
        key = (match.subscription_id, match.filter_version, match.classifier_version)
        if key in survivor_match_keys:
            await db.delete(match)
        else:
            match.paper_id = survivor_id
    loser_feed_ids = select(FeedItem.daily_feed_id).where(FeedItem.paper_id == survivor_id)
    await db.execute(
        delete(FeedItem).where(
            FeedItem.paper_id == loser_id,
            FeedItem.daily_feed_id.in_(loser_feed_ids),
        )
    )
    await db.execute(
        update(FeedItem).where(FeedItem.paper_id == loser_id).values(paper_id=survivor_id)
    )

    await redirect_merged_paper_relations(db, survivor_id=survivor_id, loser_id=loser_id)
    await db.execute(
        update(PaperIdAlias)
        .where(PaperIdAlias.canonical_paper_id == loser_id)
        .values(canonical_paper_id=survivor_id)
    )
    await db.execute(
        insert(PaperIdAlias)
        .values(old_paper_id=loser_id, canonical_paper_id=survivor_id, reason="identifier_merge")
        .on_conflict_do_update(
            index_elements=[PaperIdAlias.old_paper_id],
            set_={"canonical_paper_id": survivor_id, "reason": "identifier_merge"},
        )
    )
    await db.delete(loser)
    await db.flush()


async def _move_source_evidence(
    db: AsyncSession,
    *,
    model: type[PaperAuthor] | type[PaperKeyword] | type[PaperTopic],
    survivor_id: int,
    loser_id: int,
) -> None:
    sources = list(
        (
            await db.scalars(
                select(model.source_platform).where(model.paper_id == loser_id).distinct()
            )
        ).all()
    )
    for source in sources:
        survivor_has_source = await db.scalar(
            select(model.paper_id)
            .where(model.paper_id == survivor_id, model.source_platform == source)
            .limit(1)
        )
        if survivor_has_source is not None:
            await db.execute(
                delete(model).where(model.paper_id == loser_id, model.source_platform == source)
            )
        else:
            await db.execute(
                update(model)
                .where(model.paper_id == loser_id, model.source_platform == source)
                .values(paper_id=survivor_id)
            )
