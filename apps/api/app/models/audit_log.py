import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ("
            "'auth.login','auth.logout','admin.access.denied',"
            "'admin.source_watch.pause','admin.source_watch.resume',"
            "'admin.source_failure.retry','admin.correction.resolve','admin.role.set',"
            "'source.recovery.dispatched','source.recovery.completed',"
            "'source.recovery.blocked','source.recovery.failed','correction.create')",
            name="audit_event_type",
        ),
        CheckConstraint(
            "actor_role IS NULL OR actor_role IN ('user','admin','system')",
            name="audit_actor_role",
        ),
        CheckConstraint(
            "outcome IN ('success','failure','denied','not_found','conflict',"
            "'accepted','replayed','no_op','blocked')",
            name="audit_outcome",
        ),
        CheckConstraint(
            "jsonb_typeof(safe_details) = 'object' AND octet_length(safe_details::text) <= 1024",
            name="audit_safe_details",
        ),
        Index("ix_audit_logs_event_created", "event_type", "created_at"),
        Index("ix_audit_logs_actor_created", "actor_user_id", "created_at"),
        Index("ix_audit_logs_target_created", "target_type", "target_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(64))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=False
    )
    actor_role: Mapped[str | None] = mapped_column(String(32))
    target_type: Mapped[str | None] = mapped_column(String(64))
    target_id: Mapped[str | None] = mapped_column(String(128))
    outcome: Mapped[str] = mapped_column(String(32))
    request_id: Mapped[str | None] = mapped_column(String(128))
    task_id: Mapped[str | None] = mapped_column(String(128))
    idempotency_key: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    safe_details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
