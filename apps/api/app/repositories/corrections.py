import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.correction_request import CorrectionRequest
from app.models.paper import Paper


@dataclass(frozen=True, slots=True)
class CorrectionView:
    id: uuid.UUID
    user_id: uuid.UUID
    paper_id: int
    paper_title: str
    field_name: str
    claimed_value: str
    reason: str
    status: str
    resolution_note: str | None
    resolved_by: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CorrectionPage:
    total: int
    items: list[CorrectionView]


async def create_correction(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    paper_id: int,
    field_name: str,
    claimed_value: str,
    reason: str,
) -> CorrectionRequest:
    row = CorrectionRequest(
        user_id=user_id,
        paper_id=paper_id,
        field_name=field_name,
        claimed_value=claimed_value,
        reason=reason,
    )
    db.add(row)
    await db.flush()
    return row


async def list_user_corrections(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    limit: int,
    offset: int,
) -> CorrectionPage:
    predicate = CorrectionRequest.user_id == user_id
    total = int(
        await db.scalar(select(func.count()).select_from(CorrectionRequest).where(predicate)) or 0
    )
    rows = (
        await db.execute(
            select(CorrectionRequest, Paper.title)
            .join(Paper, Paper.id == CorrectionRequest.paper_id)
            .where(predicate)
            .order_by(CorrectionRequest.created_at.desc(), CorrectionRequest.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return CorrectionPage(total=total, items=[_view(row, title) for row, title in rows])


async def list_admin_corrections(
    db: AsyncSession,
    *,
    status: str | None,
    limit: int,
    offset: int,
) -> CorrectionPage:
    predicates = [] if status is None else [CorrectionRequest.status == status]
    total = int(
        await db.scalar(select(func.count()).select_from(CorrectionRequest).where(*predicates)) or 0
    )
    rows = (
        await db.execute(
            select(CorrectionRequest, Paper.title)
            .join(Paper, Paper.id == CorrectionRequest.paper_id)
            .where(*predicates)
            .order_by(CorrectionRequest.created_at.desc(), CorrectionRequest.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return CorrectionPage(total=total, items=[_view(row, title) for row, title in rows])


def _view(row: CorrectionRequest, paper_title: str) -> CorrectionView:
    return CorrectionView(
        id=row.id,
        user_id=row.user_id,
        paper_id=row.paper_id,
        paper_title=paper_title,
        field_name=row.field_name,
        claimed_value=row.claimed_value,
        reason=row.reason,
        status=row.status,
        resolution_note=row.resolution_note,
        resolved_by=row.resolved_by,
        resolved_at=row.resolved_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
