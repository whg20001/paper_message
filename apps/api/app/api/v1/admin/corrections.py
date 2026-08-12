import uuid
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Query, Request, Response

from app.api.v1.admin.source_watches import _response
from app.dependencies.admin import AdminAuthDep, require_admin_command_request
from app.dependencies.database import DBSessionDep, SettingsDep
from app.repositories.corrections import list_admin_corrections
from app.schemas.admin import AdminMutationResponse
from app.schemas.correction import (
    AdminCorrectionListResponse,
    AdminCorrectionResponse,
    CorrectionField,
    CorrectionResolve,
    CorrectionStatus,
)
from app.services.admin_commands import ResolveCorrectionCommand, execute_admin_command

router = APIRouter(prefix="/corrections")


@router.get("", response_model=AdminCorrectionListResponse)
async def list_corrections(
    response: Response,
    _: AdminAuthDep,
    db: DBSessionDep,
    status: Literal["pending", "accepted", "rejected"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminCorrectionListResponse:
    page = await list_admin_corrections(db, status=status, limit=limit, offset=offset)
    response.headers["Cache-Control"] = "no-store"
    return AdminCorrectionListResponse(
        total=page.total,
        limit=limit,
        offset=offset,
        items=[
            AdminCorrectionResponse(
                id=item.id,
                user_id=item.user_id,
                paper_id=item.paper_id,
                paper_title=item.paper_title,
                field_name=cast(CorrectionField, item.field_name),
                claimed_value=item.claimed_value,
                reason=item.reason,
                status=cast(CorrectionStatus, item.status),
                resolution_note=item.resolution_note,
                resolved_by=item.resolved_by,
                resolved_at=item.resolved_at,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
            for item in page.items
        ],
    )


@router.post("/{correction_id}/resolve", response_model=AdminMutationResponse)
async def resolve_correction(
    correction_id: uuid.UUID,
    payload: CorrectionResolve,
    request: Request,
    auth: AdminAuthDep,
    db: DBSessionDep,
    settings: SettingsDep,
) -> AdminMutationResponse | Response:
    key = await require_admin_command_request(
        request,
        auth,
        db,
        settings,
        event_type="admin.correction.resolve",
        target_type="correction_request",
        target_id=str(correction_id),
    )
    result = await execute_admin_command(
        db,
        request=request,
        settings=settings,
        actor=auth.user,
        idempotency_key=key,
        command=ResolveCorrectionCommand(
            correction_id=correction_id,
            status=payload.status,
            resolution_note=payload.resolution_note,
        ),
    )
    return _response(result)
