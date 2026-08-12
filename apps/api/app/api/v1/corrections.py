from typing import Annotated, cast

from fastapi import APIRouter, Query, Request, Response, status

from app.dependencies.auth import CurrentAuthDep, require_authenticated_csrf
from app.dependencies.database import DBSessionDep, SettingsDep
from app.repositories.corrections import CorrectionView, list_user_corrections
from app.schemas.correction import (
    CorrectionCreate,
    CorrectionField,
    CorrectionListResponse,
    CorrectionResponse,
    CorrectionStatus,
)
from app.services.corrections import submit_correction

router = APIRouter(prefix="/corrections", tags=["corrections"])


@router.post("", response_model=CorrectionResponse, status_code=status.HTTP_201_CREATED)
async def create(
    payload: CorrectionCreate,
    request: Request,
    response: Response,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    settings: SettingsDep,
) -> CorrectionResponse:
    require_authenticated_csrf(request, auth, settings)
    row, paper_title = await submit_correction(
        db,
        request=request,
        settings=settings,
        user_id=auth.user.id,
        actor_role=auth.user.role,
        paper_id=payload.paper_id,
        field_name=payload.field_name,
        claimed_value=payload.claimed_value,
        reason=payload.reason,
    )
    response.headers["Cache-Control"] = "no-store"
    return CorrectionResponse(
        id=row.id,
        paper_id=row.paper_id,
        paper_title=paper_title,
        field_name=cast(CorrectionField, row.field_name),
        claimed_value=row.claimed_value,
        reason=row.reason,
        status=cast(CorrectionStatus, row.status),
        resolution_note=row.resolution_note,
        resolved_at=row.resolved_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("", response_model=CorrectionListResponse)
async def list_own(
    response: Response,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CorrectionListResponse:
    page = await list_user_corrections(db, user_id=auth.user.id, limit=limit, offset=offset)
    response.headers["Cache-Control"] = "no-store"
    return CorrectionListResponse(
        total=page.total,
        limit=limit,
        offset=offset,
        items=[_response(item) for item in page.items],
    )


def _response(item: CorrectionView) -> CorrectionResponse:
    return CorrectionResponse(
        id=item.id,
        paper_id=item.paper_id,
        paper_title=item.paper_title,
        field_name=cast(CorrectionField, item.field_name),
        claimed_value=item.claimed_value,
        reason=item.reason,
        status=cast(CorrectionStatus, item.status),
        resolution_note=item.resolution_note,
        resolved_at=item.resolved_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )
