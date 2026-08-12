import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from typing import Literal

from fastapi import Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.admin_command import AdminCommand
from app.models.audit_log import AuditLog
from app.models.correction_request import CorrectionRequest
from app.models.recovery_request import RecoveryRequest
from app.models.source_run_failure import SourceRunFailure
from app.models.source_watch import SourceWatch
from app.models.user import User
from app.security.sessions import utc_now
from app.services.audit import record_audit_event
from app.services.client_identity import audit_ip_hash


@dataclass(frozen=True, slots=True)
class PauseWatchCommand:
    watch_id: int


@dataclass(frozen=True, slots=True)
class ResumeWatchCommand:
    watch_id: int


@dataclass(frozen=True, slots=True)
class RetrySourceFailureCommand:
    failure_id: int


@dataclass(frozen=True, slots=True)
class ResolveCorrectionCommand:
    correction_id: uuid.UUID
    status: Literal["accepted", "rejected"]
    resolution_note: str | None


AdminCommandInput = (
    PauseWatchCommand | ResumeWatchCommand | RetrySourceFailureCommand | ResolveCorrectionCommand
)


@dataclass(frozen=True, slots=True)
class AdminCommandResult:
    status: str
    http_status: int
    audit_event_id: int
    recovery_request_id: uuid.UUID | None = None
    blocked_reason: str | None = None
    replayed: bool = False


@dataclass(slots=True)
class _Execution:
    status: str
    http_status: int
    event_type: str
    outcome: str
    target_type: str
    target_id: str
    details: dict[str, str]
    recovery_failure: SourceRunFailure | None = None
    existing_recovery: RecoveryRequest | None = None


async def execute_admin_command(
    db: AsyncSession,
    *,
    request: Request,
    settings: Settings,
    actor: User,
    idempotency_key: uuid.UUID,
    command: AdminCommandInput,
) -> AdminCommandResult:
    command_type, target_type, target_id, canonical = _describe(command)
    fingerprint = _fingerprint(settings, canonical)
    lock_key = f"{actor.id}:{idempotency_key}"
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": lock_key},
    )
    existing = await db.scalar(
        select(AdminCommand).where(
            AdminCommand.actor_user_id == actor.id,
            AdminCommand.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_fingerprint != fingerprint:
            audit_event_id = existing.audit_log_id
            await db.rollback()
            return AdminCommandResult(
                status="idempotency_conflict",
                http_status=409,
                audit_event_id=audit_event_id,
            )
        existing.replay_count += 1
        await db.commit()
        return await _replayed_result(db, existing)

    execution = await _execute(db, actor=actor, command=command)
    audit = await record_audit_event(
        db,
        event_type=execution.event_type,
        outcome=execution.outcome,
        actor_user_id=actor.id,
        actor_role=actor.role,
        target_type=execution.target_type,
        target_id=execution.target_id,
        idempotency_key=idempotency_key,
        ip_hash=audit_ip_hash(request, settings),
        safe_details=execution.details,
    )
    command_row = AdminCommand(
        actor_user_id=actor.id,
        command_type=command_type,
        target_type=target_type,
        target_id=target_id,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        result_status=execution.status,
        http_status=execution.http_status,
        audit_log_id=audit.id,
    )
    db.add(command_row)
    await db.flush()

    recovery: RecoveryRequest | None = execution.existing_recovery
    if execution.recovery_failure is not None:
        failure = execution.recovery_failure
        watch = await db.get(SourceWatch, failure.source_watch_id)
        if watch is None:
            raise RuntimeError("Source failure lost its Watch during command execution")
        recovery = RecoveryRequest(
            source_run_failure_id=failure.id,
            source_watch_id=watch.id,
            requested_by=actor.id,
            admin_command_id=command_row.id,
            status="pending",
            blocked_reason=_watch_blocked_reason(watch),
        )
        db.add(recovery)
        failure.status = "recovery_requested"
        failure.resolved_at = None
        watch.next_run_at = utc_now()
        await db.flush()
    await db.commit()
    return AdminCommandResult(
        status=execution.status,
        http_status=execution.http_status,
        audit_event_id=audit.id,
        recovery_request_id=recovery.id if recovery is not None else None,
        blocked_reason=recovery.blocked_reason if recovery is not None else None,
    )


async def _execute(
    db: AsyncSession,
    *,
    actor: User,
    command: AdminCommandInput,
) -> _Execution:
    if isinstance(command, PauseWatchCommand):
        return await _pause_watch(db, command.watch_id)
    if isinstance(command, ResumeWatchCommand):
        return await _resume_watch(db, command.watch_id)
    if isinstance(command, RetrySourceFailureCommand):
        return await _retry_failure(db, command.failure_id)
    return await _resolve_correction(db, actor=actor, command=command)


async def _pause_watch(db: AsyncSession, watch_id: int) -> _Execution:
    watch = await db.scalar(select(SourceWatch).where(SourceWatch.id == watch_id).with_for_update())
    if watch is None:
        return _missing("admin.source_watch.pause", "source_watch", str(watch_id))
    source = _source(watch.source_platform)
    if watch.pause_reason_code == "admin_manual":
        return _Execution(
            "already_paused",
            200,
            "admin.source_watch.pause",
            "no_op",
            "source_watch",
            str(watch.id),
            {
                "result_status": "already_paused",
                "source": source,
                "watch_state": "manual_paused",
            },
        )
    watch.paused_at = utc_now()
    watch.resume_at = None
    watch.pause_reason_code = "admin_manual"
    return _Execution(
        "paused",
        200,
        "admin.source_watch.pause",
        "success",
        "source_watch",
        str(watch.id),
        {"result_status": "paused", "source": source, "watch_state": "manual_paused"},
    )


async def _resume_watch(db: AsyncSession, watch_id: int) -> _Execution:
    watch = await db.scalar(select(SourceWatch).where(SourceWatch.id == watch_id).with_for_update())
    if watch is None:
        return _missing("admin.source_watch.resume", "source_watch", str(watch_id))
    source = _source(watch.source_platform)
    if watch.paused_at is None:
        return _Execution(
            "already_active",
            200,
            "admin.source_watch.resume",
            "no_op",
            "source_watch",
            str(watch.id),
            {
                "result_status": "already_active",
                "source": source,
                "watch_state": "active" if watch.enabled else "disabled",
            },
        )
    watch.paused_at = None
    watch.resume_at = None
    watch.pause_reason_code = None
    watch.next_run_at = utc_now()
    return _Execution(
        "resumed",
        200,
        "admin.source_watch.resume",
        "success",
        "source_watch",
        str(watch.id),
        {
            "result_status": "resumed",
            "source": source,
            "watch_state": "active" if watch.enabled else "disabled",
        },
    )


async def _retry_failure(db: AsyncSession, failure_id: int) -> _Execution:
    failure = await db.scalar(
        select(SourceRunFailure).where(SourceRunFailure.id == failure_id).with_for_update()
    )
    if failure is None:
        return _missing("admin.source_failure.retry", "source_run_failure", str(failure_id))
    if failure.status == "resolved" or not failure.retryable or failure.source_watch_id is None:
        return _Execution(
            "failure_not_retryable",
            409,
            "admin.source_failure.retry",
            "conflict",
            "source_run_failure",
            str(failure.id),
            {"reason_code": "failure_not_retryable", "failure_kind": "source_run"},
        )
    active = await db.scalar(
        select(RecoveryRequest)
        .where(
            RecoveryRequest.source_run_failure_id == failure.id,
            RecoveryRequest.status.in_(("pending", "dispatched")),
        )
        .with_for_update()
    )
    source = _source(failure.source_platform)
    if active is not None:
        return _Execution(
            "retry_already_pending",
            200,
            "admin.source_failure.retry",
            "no_op",
            "source_run_failure",
            str(failure.id),
            {
                "result_status": "retry_already_pending",
                "source": source,
                "failure_kind": "source_run",
                "recovery_status": active.status,
            },
            existing_recovery=active,
        )
    watch = await db.get(SourceWatch, failure.source_watch_id)
    if watch is None:
        return _missing("admin.source_failure.retry", "source_run_failure", str(failure.id))
    details = {
        "result_status": "retry_accepted",
        "source": source,
        "failure_kind": "source_run",
        "recovery_status": "pending",
    }
    blocked_reason = _watch_blocked_reason(watch)
    if blocked_reason is not None:
        details["reason_code"] = blocked_reason
    return _Execution(
        "retry_accepted",
        202,
        "admin.source_failure.retry",
        "accepted",
        "source_run_failure",
        str(failure.id),
        details,
        recovery_failure=failure,
    )


async def _resolve_correction(
    db: AsyncSession,
    *,
    actor: User,
    command: ResolveCorrectionCommand,
) -> _Execution:
    correction = await db.scalar(
        select(CorrectionRequest)
        .where(CorrectionRequest.id == command.correction_id)
        .with_for_update()
    )
    if correction is None:
        return _missing(
            "admin.correction.resolve", "correction_request", str(command.correction_id)
        )
    if correction.status != "pending":
        if correction.status == command.status:
            return _Execution(
                "already_resolved",
                200,
                "admin.correction.resolve",
                "no_op",
                "correction_request",
                str(correction.id),
                {
                    "result_status": "already_resolved",
                    "correction_status": correction.status,
                },
            )
        return _Execution(
            "correction_conflict",
            409,
            "admin.correction.resolve",
            "conflict",
            "correction_request",
            str(correction.id),
            {
                "reason_code": "conflicting_resolution",
                "correction_status": correction.status,
            },
        )
    correction.status = command.status
    correction.resolution_note = command.resolution_note
    correction.resolved_by = actor.id
    correction.resolved_at = utc_now()
    result_status = "correction_accepted" if command.status == "accepted" else "correction_rejected"
    return _Execution(
        result_status,
        200,
        "admin.correction.resolve",
        "success",
        "correction_request",
        str(correction.id),
        {"result_status": result_status, "correction_status": command.status},
    )


async def _replayed_result(db: AsyncSession, command: AdminCommand) -> AdminCommandResult:
    audit = await db.get(AuditLog, command.audit_log_id)
    recovery = await db.scalar(
        select(RecoveryRequest).where(RecoveryRequest.admin_command_id == command.id)
    )
    if recovery is None and command.command_type == "source_failure.retry":
        try:
            failure_id = int(command.target_id)
        except ValueError:
            failure_id = -1
        recovery = await db.scalar(
            select(RecoveryRequest)
            .where(RecoveryRequest.source_run_failure_id == failure_id)
            .order_by(RecoveryRequest.created_at.desc())
            .limit(1)
        )
    blocked_reason = None
    if audit is not None:
        candidate = audit.safe_details.get("reason_code")
        if candidate in {
            "manual_pause",
            "automatic_pause",
            "watch_disabled",
            "source_circuit",
            "claim_lease",
        }:
            blocked_reason = str(candidate)
    return AdminCommandResult(
        status=command.result_status,
        http_status=command.http_status,
        audit_event_id=command.audit_log_id,
        recovery_request_id=recovery.id if recovery is not None else None,
        blocked_reason=blocked_reason,
        replayed=True,
    )


def _describe(command: AdminCommandInput) -> tuple[str, str, str, dict[str, object]]:
    if isinstance(command, PauseWatchCommand):
        return (
            "source_watch.pause",
            "source_watch",
            str(command.watch_id),
            {"command": "source_watch.pause", "watch_id": command.watch_id},
        )
    if isinstance(command, ResumeWatchCommand):
        return (
            "source_watch.resume",
            "source_watch",
            str(command.watch_id),
            {"command": "source_watch.resume", "watch_id": command.watch_id},
        )
    if isinstance(command, RetrySourceFailureCommand):
        return (
            "source_failure.retry",
            "source_run_failure",
            str(command.failure_id),
            {"command": "source_failure.retry", "failure_id": command.failure_id},
        )
    return (
        "correction.resolve",
        "correction_request",
        str(command.correction_id),
        {
            "command": "correction.resolve",
            "correction_id": str(command.correction_id),
            "status": command.status,
            "resolution_note": command.resolution_note,
        },
    )


def _fingerprint(settings: Settings, canonical: dict[str, object]) -> str:
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    key = settings.audit_ip_hash_key.get_secret_value().encode("utf-8")
    return hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def _missing(event_type: str, target_type: str, target_id: str) -> _Execution:
    return _Execution(
        "not_found",
        404,
        event_type,
        "not_found",
        target_type,
        target_id,
        {"reason_code": "missing_target"},
    )


def _watch_blocked_reason(watch: SourceWatch) -> str | None:
    if not watch.enabled:
        return "watch_disabled"
    if watch.pause_reason_code == "admin_manual":
        return "manual_pause"
    if watch.paused_at is not None:
        return "automatic_pause"
    return None


def _source(value: str) -> str:
    return value if value in {"crossref", "openalex", "arxiv"} else "unknown"
