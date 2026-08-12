import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

SourcePlatform = Literal["crossref", "openalex", "arxiv", "unknown"]
WatchState = Literal["active", "disabled", "manual_paused", "automatic_paused"]
FailureKind = Literal["record_rejection", "source_run"]
FailureStatus = Literal["open", "recovery_requested", "resolved"]
RecoveryStatus = Literal["pending", "dispatched", "completed", "failed", "cancelled"]
BlockedReason = Literal[
    "manual_pause",
    "automatic_pause",
    "watch_disabled",
    "source_circuit",
    "claim_lease",
]


class AdminSourceWatchResponse(BaseModel):
    id: int
    source: SourcePlatform
    watch_type: Literal["journal", "category"]
    scope_label: str
    enabled: bool
    state: WatchState
    pause_reason_code: str | None
    poll_interval_seconds: int
    next_run_at: datetime
    last_attempt_at: datetime | None
    last_success_at: datetime | None
    consecutive_errors: int
    last_error_code: str | None


class AdminSourceWatchListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AdminSourceWatchResponse]


class AdminFailureResponse(BaseModel):
    id: int
    kind: FailureKind
    source: SourcePlatform
    error_code: str
    status: FailureStatus
    retryable: bool
    attempt_count: int
    occurred_at: datetime
    source_watch_id: int | None
    recovery_request_id: uuid.UUID | None = None
    recovery_status: RecoveryStatus | None = None


class AdminFailureListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AdminFailureResponse]


class AdminMutationResponse(BaseModel):
    status: Literal[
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
    audit_event_id: int
    recovery_request_id: uuid.UUID | None = None
    blocked_reason: BlockedReason | None = None
