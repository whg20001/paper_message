import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.dependencies.auth import CurrentAuth, OptionalAuthDep, require_authenticated_csrf
from app.dependencies.database import DBSessionDep, SettingsDep
from app.services.audit import record_audit_event
from app.services.client_identity import audit_ip_hash


async def get_admin_auth(
    request: Request,
    auth: OptionalAuthDep,
    db: DBSessionDep,
    settings: SettingsDep,
) -> CurrentAuth:
    if auth is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    if auth.user.role != "admin":
        await record_audit_event(
            db,
            event_type="admin.access.denied",
            outcome="denied",
            actor_user_id=auth.user.id,
            actor_role=auth.user.role,
            target_type="admin_route",
            ip_hash=audit_ip_hash(request, settings),
            safe_details={"reason_code": "non_admin"},
        )
        await db.commit()
        raise HTTPException(status_code=404, detail="Resource not found")
    return auth


AdminAuthDep = Annotated[CurrentAuth, Depends(get_admin_auth)]


async def require_admin_command_request(
    request: Request,
    auth: CurrentAuth,
    db: AsyncSession,
    settings: Settings,
    *,
    event_type: str,
    target_type: str,
    target_id: str,
) -> uuid.UUID:
    try:
        require_authenticated_csrf(request, auth, settings)
    except HTTPException:
        await _record_denied_command(
            request,
            auth,
            db,
            settings,
            event_type=event_type,
            target_type=target_type,
            target_id=target_id,
            reason_code="csrf_failed",
        )
        raise
    raw_key = request.headers.get("idempotency-key", "")
    try:
        return uuid.UUID(raw_key)
    except ValueError:
        await _record_denied_command(
            request,
            auth,
            db,
            settings,
            event_type=event_type,
            target_type=target_type,
            target_id=target_id,
            reason_code="invalid_idempotency_key",
        )
        raise HTTPException(status_code=400, detail="A valid Idempotency-Key is required") from None


async def _record_denied_command(
    request: Request,
    auth: CurrentAuth,
    db: AsyncSession,
    settings: Settings,
    *,
    event_type: str,
    target_type: str,
    target_id: str,
    reason_code: str,
) -> None:
    await record_audit_event(
        db,
        event_type=event_type,
        outcome="denied",
        actor_user_id=auth.user.id,
        actor_role=auth.user.role,
        target_type=target_type,
        target_id=target_id,
        ip_hash=audit_ip_hash(request, settings),
        safe_details={"reason_code": reason_code},
    )
    await db.commit()
