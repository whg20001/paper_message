from typing import Annotated, Literal, cast

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from app.dependencies.admin import AdminAuthDep, require_admin_command_request
from app.dependencies.database import DBSessionDep, SettingsDep
from app.repositories.admin_queries import list_admin_watches
from app.schemas.admin import (
    AdminMutationResponse,
    AdminSourceWatchListResponse,
    AdminSourceWatchResponse,
    SourcePlatform,
    WatchState,
)
from app.services.admin_commands import (
    PauseWatchCommand,
    ResumeWatchCommand,
    execute_admin_command,
)

router = APIRouter(prefix="/source-watches")


@router.get("", response_model=AdminSourceWatchListResponse)
async def list_watches(
    response: Response,
    _: AdminAuthDep,
    db: DBSessionDep,
    source: Literal["crossref", "openalex", "arxiv"] | None = None,
    state: Literal["active", "disabled", "manual_paused", "automatic_paused"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminSourceWatchListResponse:
    page = await list_admin_watches(db, source=source, state=state, limit=limit, offset=offset)
    response.headers["Cache-Control"] = "no-store"
    return AdminSourceWatchListResponse(
        total=page.total,
        limit=limit,
        offset=offset,
        items=[
            AdminSourceWatchResponse(
                id=item.id,
                source=cast(SourcePlatform, item.source),
                watch_type=cast(Literal["journal", "category"], item.watch_type),
                scope_label=item.scope_label,
                enabled=item.enabled,
                state=cast(WatchState, item.state),
                pause_reason_code=item.pause_reason_code,
                poll_interval_seconds=item.poll_interval_seconds,
                next_run_at=item.next_run_at,
                last_attempt_at=item.last_attempt_at,
                last_success_at=item.last_success_at,
                consecutive_errors=item.consecutive_errors,
                last_error_code=item.last_error_code,
            )
            for item in page.items
        ],
    )


@router.post("/{watch_id}/pause", response_model=AdminMutationResponse)
async def pause(
    watch_id: int,
    request: Request,
    auth: AdminAuthDep,
    db: DBSessionDep,
    settings: SettingsDep,
) -> AdminMutationResponse | JSONResponse:
    key = await require_admin_command_request(
        request,
        auth,
        db,
        settings,
        event_type="admin.source_watch.pause",
        target_type="source_watch",
        target_id=str(watch_id),
    )
    result = await execute_admin_command(
        db,
        request=request,
        settings=settings,
        actor=auth.user,
        idempotency_key=key,
        command=PauseWatchCommand(watch_id),
    )
    return _response(result)


@router.post("/{watch_id}/resume", response_model=AdminMutationResponse)
async def resume(
    watch_id: int,
    request: Request,
    auth: AdminAuthDep,
    db: DBSessionDep,
    settings: SettingsDep,
) -> AdminMutationResponse | JSONResponse:
    key = await require_admin_command_request(
        request,
        auth,
        db,
        settings,
        event_type="admin.source_watch.resume",
        target_type="source_watch",
        target_id=str(watch_id),
    )
    result = await execute_admin_command(
        db,
        request=request,
        settings=settings,
        actor=auth.user,
        idempotency_key=key,
        command=ResumeWatchCommand(watch_id),
    )
    return _response(result)


def _response(result: object) -> AdminMutationResponse | JSONResponse:
    from app.services.admin_commands import AdminCommandResult

    typed = cast(AdminCommandResult, result)
    if typed.http_status >= 400:
        raise HTTPException(
            status_code=typed.http_status,
            detail="Resource not found" if typed.http_status == 404 else "Command conflict",
            headers={"X-Audit-Event-ID": str(typed.audit_event_id)},
        )
    payload = AdminMutationResponse(
        status=cast(AnyAdminStatus, typed.status),
        audit_event_id=typed.audit_event_id,
        recovery_request_id=typed.recovery_request_id,
        blocked_reason=cast(AnyBlockedReason, typed.blocked_reason),
    )
    if typed.http_status == 200:
        return payload
    return JSONResponse(status_code=typed.http_status, content=payload.model_dump(mode="json"))


AnyAdminStatus = Literal[
    "paused",
    "already_paused",
    "resumed",
    "already_active",
    "retry_accepted",
    "retry_already_pending",
    "correction_accepted",
    "correction_rejected",
    "already_resolved",
]
AnyBlockedReason = Literal[
    "manual_pause",
    "automatic_pause",
    "watch_disabled",
    "source_circuit",
    "claim_lease",
]
