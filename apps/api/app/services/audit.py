import json
import uuid
from collections.abc import Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import is_safe_correlation_id, request_id_context, task_id_context
from app.models.audit_log import AuditLog

EVENT_DETAIL_KEYS: dict[str, frozenset[str]] = {
    "auth.login": frozenset({"reason_code", "result_status"}),
    "auth.logout": frozenset({"result_status"}),
    "admin.access.denied": frozenset({"reason_code"}),
    "admin.source_watch.pause": frozenset(
        {"reason_code", "result_status", "source", "watch_state"}
    ),
    "admin.source_watch.resume": frozenset(
        {"reason_code", "result_status", "source", "watch_state"}
    ),
    "admin.source_failure.retry": frozenset(
        {"reason_code", "result_status", "source", "failure_kind", "recovery_status"}
    ),
    "admin.correction.resolve": frozenset({"reason_code", "result_status", "correction_status"}),
    "admin.role.set": frozenset({"result_status", "role"}),
    "source.recovery.dispatched": frozenset({"source", "recovery_status"}),
    "source.recovery.completed": frozenset({"source", "recovery_status"}),
    "source.recovery.blocked": frozenset({"reason_code", "source", "recovery_status"}),
    "source.recovery.failed": frozenset({"reason_code", "source", "recovery_status"}),
    "correction.create": frozenset({"correction_status"}),
}
OUTCOMES = frozenset(
    {
        "success",
        "failure",
        "denied",
        "not_found",
        "conflict",
        "accepted",
        "replayed",
        "no_op",
        "blocked",
    }
)
DETAIL_VALUES: dict[str, frozenset[str]] = {
    "reason_code": frozenset(
        {
            "invalid_credentials",
            "non_admin",
            "csrf_failed",
            "invalid_idempotency_key",
            "idempotency_mismatch",
            "missing_target",
            "conflicting_resolution",
            "failure_not_retryable",
            "same_role",
            "manual_pause",
            "automatic_pause",
            "watch_disabled",
            "source_circuit",
            "claim_lease",
            "max_retries",
            "terminal_source_error",
        }
    ),
    "result_status": frozenset(
        {
            "login_succeeded",
            "login_failed",
            "logout_succeeded",
            "paused",
            "already_paused",
            "resumed",
            "already_active",
            "retry_accepted",
            "retry_already_pending",
            "correction_accepted",
            "correction_rejected",
            "already_resolved",
            "role_updated",
            "role_unchanged",
        }
    ),
    "source": frozenset({"crossref", "openalex", "arxiv", "unknown"}),
    "watch_state": frozenset({"active", "disabled", "manual_paused", "automatic_paused"}),
    "failure_kind": frozenset({"record_rejection", "source_run"}),
    "correction_status": frozenset({"pending", "accepted", "rejected"}),
    "role": frozenset({"user", "admin"}),
    "recovery_status": frozenset({"pending", "dispatched", "completed", "failed", "cancelled"}),
}


async def record_audit_event(
    db: AsyncSession,
    *,
    event_type: str,
    outcome: str,
    actor_user_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    idempotency_key: uuid.UUID | None = None,
    ip_hash: str | None = None,
    safe_details: Mapping[str, str] | None = None,
    request_id: str | None = None,
    task_id: str | None = None,
) -> AuditLog:
    details = validate_safe_details(event_type, safe_details or {})
    if outcome not in OUTCOMES:
        raise ValueError("Unsupported audit outcome")
    if actor_role not in {None, "user", "admin", "system"}:
        raise ValueError("Unsupported audit actor role")
    row = AuditLog(
        event_type=event_type,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        target_type=_bounded(target_type, 64),
        target_id=_bounded(target_id, 128),
        outcome=outcome,
        request_id=_safe_context(request_id or request_id_context.get()),
        task_id=_safe_context(task_id or task_id_context.get()),
        idempotency_key=idempotency_key,
        ip_hash=ip_hash,
        safe_details=details,
    )
    db.add(row)
    await db.flush()
    return row


def validate_safe_details(event_type: str, details: Mapping[str, str]) -> dict[str, str]:
    allowed_keys = EVENT_DETAIL_KEYS.get(event_type)
    if allowed_keys is None:
        raise ValueError("Unsupported audit event type")
    if set(details) - allowed_keys:
        raise ValueError("Unsupported audit detail key")
    result: dict[str, str] = {}
    for key, value in details.items():
        if value not in DETAIL_VALUES[key]:
            raise ValueError("Unsupported audit detail value")
        result[key] = value
    if len(json.dumps(result, separators=(",", ":"), ensure_ascii=True).encode("ascii")) > 1024:
        raise ValueError("Audit details exceed the size limit")
    return result


def _safe_context(value: str | None) -> str | None:
    return value if value and value != "-" and is_safe_correlation_id(value) else None


def _bounded(value: str | None, maximum: int) -> str | None:
    if value is None:
        return None
    if len(value) > maximum or not value.isascii():
        raise ValueError("Audit target value is not bounded opaque ASCII")
    return value


__all__ = ["EVENT_DETAIL_KEYS", "record_audit_event", "validate_safe_details"]
