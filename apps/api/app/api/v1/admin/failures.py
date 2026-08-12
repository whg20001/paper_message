from typing import Annotated, Literal, cast

from fastapi import APIRouter, Query, Request, Response

from app.api.v1.admin.source_watches import _response
from app.dependencies.admin import AdminAuthDep, require_admin_command_request
from app.dependencies.database import DBSessionDep, SettingsDep
from app.repositories.admin_queries import list_admin_failures
from app.schemas.admin import (
    AdminFailureListResponse,
    AdminFailureResponse,
    AdminMutationResponse,
    FailureKind,
    FailureStatus,
    RecoveryStatus,
    SourcePlatform,
)
from app.services.admin_commands import RetrySourceFailureCommand, execute_admin_command

router = APIRouter()


@router.get("/failures", response_model=AdminFailureListResponse)
async def list_failures(
    response: Response,
    _: AdminAuthDep,
    db: DBSessionDep,
    kind: Literal["record_rejection", "source_run"] | None = None,
    status: Literal["open", "recovery_requested", "resolved"] | None = None,
    source: Literal["crossref", "openalex", "arxiv"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminFailureListResponse:
    page = await list_admin_failures(
        db,
        kind=kind,
        status=status,
        source=source,
        limit=limit,
        offset=offset,
    )
    response.headers["Cache-Control"] = "no-store"
    return AdminFailureListResponse(
        total=page.total,
        limit=limit,
        offset=offset,
        items=[
            AdminFailureResponse(
                id=item.id,
                kind=cast(FailureKind, item.kind),
                source=cast(SourcePlatform, item.source),
                error_code=item.error_code,
                status=cast(FailureStatus, item.status),
                retryable=item.retryable,
                attempt_count=item.attempt_count,
                occurred_at=item.occurred_at,
                source_watch_id=item.source_watch_id,
                recovery_request_id=item.recovery_request_id,
                recovery_status=cast(RecoveryStatus | None, item.recovery_status),
            )
            for item in page.items
        ],
    )


@router.post(
    "/source-run-failures/{failure_id}/retry",
    response_model=AdminMutationResponse,
)
async def retry_failure(
    failure_id: int,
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
        event_type="admin.source_failure.retry",
        target_type="source_run_failure",
        target_id=str(failure_id),
    )
    result = await execute_admin_command(
        db,
        request=request,
        settings=settings,
        actor=auth.user,
        idempotency_key=key,
        command=RetrySourceFailureCommand(failure_id),
    )
    return _response(result)
