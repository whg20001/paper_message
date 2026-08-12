import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RecoveryRequest(Base):
    __tablename__ = "recovery_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','dispatched','completed','failed','cancelled')",
            name="recovery_request_status",
        ),
        CheckConstraint(
            "blocked_reason IS NULL OR blocked_reason IN "
            "('manual_pause','automatic_pause','watch_disabled','source_circuit','claim_lease')",
            name="recovery_request_blocked_reason",
        ),
        CheckConstraint("dispatch_attempt_count >= 0", name="recovery_request_dispatch_attempts"),
        CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL AND failed_at IS NULL) OR "
            "(status = 'failed' AND failed_at IS NOT NULL AND completed_at IS NULL) OR "
            "(status NOT IN ('completed','failed') AND completed_at IS NULL AND failed_at IS NULL)",
            name="recovery_request_completion",
        ),
        UniqueConstraint("admin_command_id", name="uq_recovery_request_admin_command"),
        Index(
            "uq_recovery_request_active_failure",
            "source_run_failure_id",
            unique=True,
            postgresql_where=text("status IN ('pending','dispatched')"),
        ),
        Index("ix_recovery_requests_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_run_failure_id: Mapped[int] = mapped_column(
        ForeignKey("source_run_failures.id", ondelete="CASCADE")
    )
    source_watch_id: Mapped[int] = mapped_column(
        ForeignKey("source_watches.id", ondelete="CASCADE")
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    admin_command_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_commands.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", server_default="pending")
    blocked_reason: Mapped[str | None] = mapped_column(String(32))
    dispatch_attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_task_id: Mapped[str | None] = mapped_column(String(128))
    last_dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
