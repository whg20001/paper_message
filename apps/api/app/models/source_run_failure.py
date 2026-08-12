from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SourceRunFailure(Base):
    __tablename__ = "source_run_failures"
    __table_args__ = (
        CheckConstraint(
            "source_platform IN ('crossref','openalex','arxiv','unknown')",
            name="source_run_failure_platform",
        ),
        CheckConstraint(
            "status IN ('open','recovery_requested','resolved')",
            name="source_run_failure_status",
        ),
        CheckConstraint("attempt_count >= 1", name="source_run_failure_attempts"),
        CheckConstraint(
            "(status = 'resolved' AND resolved_at IS NOT NULL) OR "
            "(status <> 'resolved' AND resolved_at IS NULL)",
            name="source_run_failure_resolution",
        ),
        Index(
            "uq_source_run_failure_unresolved_watch",
            "source_watch_id",
            unique=True,
            postgresql_where=text("source_watch_id IS NOT NULL AND status <> 'resolved'"),
        ),
        Index("ix_source_run_failures_status_time", "status", "last_failed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_watch_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("source_watches.id", ondelete="SET NULL")
    )
    source_platform: Mapped[str] = mapped_column(String(32))
    error_code: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="open", server_default="open")
    retryable: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    attempt_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    first_failed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_failed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
