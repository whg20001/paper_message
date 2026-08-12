import uuid

from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.correction_request import CorrectionRequest
from app.repositories.corrections import create_correction
from app.repositories.papers import get_visible_paper
from app.services.audit import record_audit_event
from app.services.client_identity import audit_ip_hash


async def submit_correction(
    db: AsyncSession,
    *,
    request: Request,
    settings: Settings,
    user_id: uuid.UUID,
    actor_role: str,
    paper_id: int,
    field_name: str,
    claimed_value: str,
    reason: str,
) -> tuple[CorrectionRequest, str]:
    paper = await get_visible_paper(db, paper_id=paper_id, user_id=user_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")
    correction = await create_correction(
        db,
        user_id=user_id,
        paper_id=paper_id,
        field_name=field_name,
        claimed_value=claimed_value,
        reason=reason,
    )
    await record_audit_event(
        db,
        event_type="correction.create",
        outcome="success",
        actor_user_id=user_id,
        actor_role=actor_role,
        target_type="correction_request",
        target_id=str(correction.id),
        ip_hash=audit_ip_hash(request, settings),
        safe_details={"correction_status": "pending"},
    )
    await db.commit()
    return correction, paper.title
