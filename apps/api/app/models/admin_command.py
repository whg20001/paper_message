import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AdminCommand(Base):
    __tablename__ = "admin_commands"
    __table_args__ = (
        CheckConstraint(
            "command_type IN ('source_watch.pause','source_watch.resume',"
            "'source_failure.retry','correction.resolve')",
            name="admin_command_type",
        ),
        CheckConstraint("replay_count >= 0", name="admin_command_replay_count"),
        CheckConstraint("http_status BETWEEN 200 AND 599", name="admin_command_http_status"),
        UniqueConstraint("actor_user_id", "idempotency_key", name="uq_admin_command_key"),
        UniqueConstraint("audit_log_id", name="uq_admin_command_audit"),
        Index("ix_admin_commands_actor_created", "actor_user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    command_type: Mapped[str] = mapped_column(String(64))
    target_type: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[str] = mapped_column(String(128))
    idempotency_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    result_status: Mapped[str] = mapped_column(String(64))
    http_status: Mapped[int] = mapped_column(SmallInteger)
    audit_log_id: Mapped[int] = mapped_column(ForeignKey("audit_logs.id", ondelete="RESTRICT"))
    replay_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
