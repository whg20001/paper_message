from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.taxonomy import TaxonomyNode


@dataclass(frozen=True, slots=True)
class TaxonomyPath:
    domain_id: int
    domain_source_id: str
    domain_name: str
    field_id: int
    field_source_id: str
    field_name: str
    subfield_id: int
    subfield_source_id: str
    subfield_name: str
    topic_id: int
    topic_source_id: str
    topic_name: str


async def upsert_taxonomy_path(
    db: AsyncSession,
    *,
    domain: dict[str, str],
    field: dict[str, str],
    subfield: dict[str, str],
    topic: dict[str, str],
) -> TaxonomyPath:
    domain_id = await _upsert_node(db, node_type="domain", value=domain, parent_id=None)
    field_id = await _upsert_node(db, node_type="field", value=field, parent_id=domain_id)
    subfield_id = await _upsert_node(db, node_type="subfield", value=subfield, parent_id=field_id)
    topic_id = await _upsert_node(db, node_type="topic", value=topic, parent_id=subfield_id)
    return TaxonomyPath(
        domain_id=domain_id,
        domain_source_id=domain["source_id"],
        domain_name=domain["display_name"],
        field_id=field_id,
        field_source_id=field["source_id"],
        field_name=field["display_name"],
        subfield_id=subfield_id,
        subfield_source_id=subfield["source_id"],
        subfield_name=subfield["display_name"],
        topic_id=topic_id,
        topic_source_id=topic["source_id"],
        topic_name=topic["display_name"],
    )


async def get_taxonomy_node(db: AsyncSession, node_id: int) -> TaxonomyNode | None:
    return await db.get(TaxonomyNode, node_id)


async def get_taxonomy_path(db: AsyncSession, topic_id: int) -> TaxonomyPath | None:
    topic = await db.get(TaxonomyNode, topic_id)
    if topic is None or topic.node_type != "topic" or topic.parent_id is None:
        return None
    subfield = await db.get(TaxonomyNode, topic.parent_id)
    if subfield is None or subfield.parent_id is None:
        return None
    field = await db.get(TaxonomyNode, subfield.parent_id)
    if field is None or field.parent_id is None:
        return None
    domain = await db.get(TaxonomyNode, field.parent_id)
    if domain is None:
        return None
    return TaxonomyPath(
        domain_id=domain.id,
        domain_source_id=domain.source_id,
        domain_name=domain.display_name,
        field_id=field.id,
        field_source_id=field.source_id,
        field_name=field.display_name,
        subfield_id=subfield.id,
        subfield_source_id=subfield.source_id,
        subfield_name=subfield.display_name,
        topic_id=topic.id,
        topic_source_id=topic.source_id,
        topic_name=topic.display_name,
    )


async def taxonomy_ancestor_ids(db: AsyncSession, node_id: int) -> tuple[int, ...]:
    result: list[int] = []
    current = await db.get(TaxonomyNode, node_id)
    while current is not None:
        result.append(current.id)
        if current.parent_id is None:
            break
        current = await db.get(TaxonomyNode, current.parent_id)
    return tuple(result)


async def list_taxonomy_nodes(db: AsyncSession, node_ids: list[int]) -> list[TaxonomyNode]:
    if not node_ids:
        return []
    return list(
        (
            await db.scalars(
                select(TaxonomyNode).where(TaxonomyNode.id.in_(node_ids)).order_by(TaxonomyNode.id)
            )
        ).all()
    )


async def _upsert_node(
    db: AsyncSession,
    *,
    node_type: str,
    value: dict[str, str],
    parent_id: int | None,
) -> int:
    node_id = await db.scalar(
        insert(TaxonomyNode)
        .values(
            source_platform="openalex",
            node_type=node_type,
            source_id=value["source_id"],
            display_name=value["display_name"],
            parent_id=parent_id,
        )
        .on_conflict_do_update(
            constraint="uq_taxonomy_node_identity",
            set_={"display_name": value["display_name"], "parent_id": parent_id},
        )
        .returning(TaxonomyNode.id)
    )
    if node_id is None:
        raise RuntimeError("Taxonomy upsert did not return an identifier")
    return int(node_id)
