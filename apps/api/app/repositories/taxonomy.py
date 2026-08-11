from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.taxonomy import TaxonomyNode
from app.services.arxiv_catalog import CATALOG_VERSION, ArxivCategory


@dataclass(frozen=True, slots=True)
class ArxivTaxonomyPath:
    category_id: int
    category_code: str
    category_name: str
    group_name: str
    archive_code: str | None
    path_label: str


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


async def upsert_arxiv_category_path(
    db: AsyncSession, *, category: ArxivCategory
) -> ArxivTaxonomyPath:
    group_id = await _upsert_arxiv_node(
        db,
        node_type="group",
        source_id=f"group:{category.group_code}",
        display_name=category.group_name,
        parent_id=None,
    )
    parent_id = group_id
    if category.archive_code and category.archive_code != category.group_code:
        parent_id = await _upsert_arxiv_node(
            db,
            node_type="archive",
            source_id=f"archive:{category.archive_code}",
            display_name=category.archive_code,
            parent_id=group_id,
        )
    category_id = await _upsert_arxiv_node(
        db,
        node_type="category",
        source_id=category.code,
        display_name=category.display_name,
        parent_id=parent_id,
    )
    return ArxivTaxonomyPath(
        category_id=category_id,
        category_code=category.code,
        category_name=category.display_name,
        group_name=category.group_name,
        archive_code=category.archive_code,
        path_label=category.path_label,
    )


async def get_arxiv_category_path(db: AsyncSession, category_id: int) -> ArxivTaxonomyPath | None:
    category = await db.get(TaxonomyNode, category_id)
    if (
        category is None
        or category.source_platform != "arxiv"
        or category.node_type != "category"
        or category.parent_id is None
    ):
        return None
    parent = await db.get(TaxonomyNode, category.parent_id)
    if parent is None:
        return None
    archive_code: str | None = None
    if parent.node_type == "archive":
        archive_code = parent.source_id.removeprefix("archive:")
        if parent.parent_id is None:
            return None
        group = await db.get(TaxonomyNode, parent.parent_id)
    else:
        group = parent
    if group is None or group.node_type != "group":
        return None
    path_label = (
        f"{group.display_name} · {archive_code} · {category.display_name}"
        if archive_code
        else f"{group.display_name} · {category.display_name}"
    )
    return ArxivTaxonomyPath(
        category_id=category.id,
        category_code=category.source_id,
        category_name=category.display_name,
        group_name=group.display_name,
        archive_code=archive_code,
        path_label=path_label,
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


async def _upsert_arxiv_node(
    db: AsyncSession,
    *,
    node_type: str,
    source_id: str,
    display_name: str,
    parent_id: int | None,
) -> int:
    node_id = await db.scalar(
        insert(TaxonomyNode)
        .values(
            source_platform="arxiv",
            node_type=node_type,
            source_id=source_id,
            display_name=display_name,
            parent_id=parent_id,
            catalog_version=CATALOG_VERSION,
            active=True,
        )
        .on_conflict_do_update(
            constraint="uq_taxonomy_node_identity",
            set_={
                "display_name": display_name,
                "parent_id": parent_id,
                "catalog_version": CATALOG_VERSION,
                "active": True,
            },
        )
        .returning(TaxonomyNode.id)
    )
    if node_id is None:
        raise RuntimeError("arXiv taxonomy upsert did not return an identifier")
    return int(node_id)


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
