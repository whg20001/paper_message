from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.paper import Paper
from app.models.paper_relation import PaperRelation


async def upsert_publication_relation(
    db: AsyncSession,
    *,
    from_paper_id: int,
    to_paper_id: int,
    status: str,
    confidence: Decimal,
    evidence: dict[str, Any],
) -> None:
    source = await db.get(Paper, from_paper_id)
    target = await db.get(Paper, to_paper_id)
    if source is None or source.record_kind != "preprint":
        raise ValueError("Publication relation source must be a Preprint")
    if target is None or target.record_kind != "journal_article":
        raise ValueError("Publication relation target must be a Journal Article")
    if source.id == target.id:
        raise ValueError("Publication relation cannot reference itself")
    if status not in {"candidate", "confirmed"}:
        raise ValueError("Publication relation status is invalid")
    existing = await db.scalar(
        select(PaperRelation).where(
            PaperRelation.from_paper_id == source.id,
            PaperRelation.to_paper_id == target.id,
            PaperRelation.relation_type == "published_as",
        )
    )
    if existing is not None and existing.status == "confirmed" and status == "candidate":
        return
    await db.execute(
        insert(PaperRelation)
        .values(
            from_paper_id=source.id,
            to_paper_id=target.id,
            relation_type="published_as",
            status=status,
            confidence=confidence,
            evidence=evidence,
        )
        .on_conflict_do_update(
            constraint="uq_paper_relation_identity",
            set_={"status": status, "confidence": confidence, "evidence": evidence},
        )
    )


async def clear_candidate_relations(db: AsyncSession, *, preprint_id: int) -> None:
    await db.execute(
        delete(PaperRelation).where(
            PaperRelation.from_paper_id == preprint_id,
            PaperRelation.status == "candidate",
        )
    )


async def redirect_merged_paper_relations(
    db: AsyncSession, *, survivor_id: int, loser_id: int
) -> None:
    target_relations = list(
        (await db.scalars(select(PaperRelation).where(PaperRelation.to_paper_id == loser_id))).all()
    )
    for relation in target_relations:
        existing = await db.scalar(
            select(PaperRelation).where(
                PaperRelation.from_paper_id == relation.from_paper_id,
                PaperRelation.to_paper_id == survivor_id,
                PaperRelation.relation_type == relation.relation_type,
            )
        )
        if existing is None:
            relation.to_paper_id = survivor_id
        else:
            if existing.status != "confirmed" and relation.status == "confirmed":
                existing.status = relation.status
                existing.confidence = relation.confidence
                existing.evidence = relation.evidence
            await db.delete(relation)
    await db.execute(
        update(PaperRelation)
        .where(PaperRelation.from_paper_id == loser_id)
        .values(from_paper_id=survivor_id)
    )
