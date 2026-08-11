import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SourceWatch(Base):
    __tablename__ = "source_watches"
    __table_args__ = (
        UniqueConstraint(
            "source_platform", "watch_type", "condition_key", name="uq_source_watch_identity"
        ),
        CheckConstraint(
            "(watch_type = 'journal' AND journal_id IS NOT NULL) OR "
            "(watch_type = 'category' AND journal_id IS NULL)",
            name="source_watch_scope",
        ),
        CheckConstraint(
            "(watch_type = 'journal' AND source_platform IN ('crossref', 'openalex')) OR "
            "(watch_type = 'category' AND source_platform = 'arxiv')",
            name="source_watch_platform",
        ),
        CheckConstraint(
            "resume_at IS NULL OR paused_at IS NOT NULL",
            name="source_watch_pause_resume",
        ),
        CheckConstraint(
            "(paused_at IS NULL AND resume_at IS NULL AND pause_reason_code IS NULL) OR "
            "(paused_at IS NOT NULL AND pause_reason_code IS NOT NULL)",
            name="source_watch_pause_reason",
        ),
        Index(
            "ix_source_watches_due_state",
            "enabled",
            "paused_at",
            "resume_at",
            "next_run_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_platform: Mapped[str] = mapped_column(String(32))
    watch_type: Mapped[str] = mapped_column(String(32))
    condition_key: Mapped[str] = mapped_column(String(255))
    journal_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("journals.id", ondelete="CASCADE"), index=True
    )
    poll_interval_seconds: Mapped[int] = mapped_column(Integer, default=3600, server_default="3600")
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    preview_lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resume_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pause_reason_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SubscriptionWatch(Base):
    __tablename__ = "subscription_watches"

    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    source_watch_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("source_watches.id", ondelete="CASCADE"),
        primary_key=True,
    )


class SourceCheckpoint(Base):
    __tablename__ = "source_checkpoints"

    source_watch_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("source_watches.id", ondelete="CASCADE"),
        primary_key=True,
    )
    high_water_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pending_window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    high_water_publication_date: Mapped[date | None] = mapped_column(Date)
    high_water_oai_date: Mapped[date | None] = mapped_column(Date)
    pending_oai_end_date: Mapped[date | None] = mapped_column(Date)
    pending_publication_start: Mapped[date | None] = mapped_column(Date)
    pending_publication_end: Mapped[date | None] = mapped_column(Date)
    bootstrap_complete: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    last_rescan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_errors: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    last_error_message: Mapped[str | None] = mapped_column(String(255))
    last_recovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
