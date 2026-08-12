import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CorrectionRequest(Base):
    __tablename__ = "correction_requests"
    __table_args__ = (
        CheckConstraint(
            "field_name IN ('title','author_name','author_affiliation','container_title',"
            "'publication_date','volume_issue_pages','identifier','other_bibliographic')",
            name="correction_field_name",
        ),
        CheckConstraint("status IN ('pending','accepted','rejected')", name="correction_status"),
        CheckConstraint(
            "char_length(btrim(claimed_value)) BETWEEN 1 AND 500",
            name="correction_claimed_value_length",
        ),
        CheckConstraint(
            "char_length(btrim(reason)) BETWEEN 10 AND 1000",
            name="correction_reason_length",
        ),
        CheckConstraint(
            "(status = 'pending' AND resolved_by IS NULL AND resolved_at IS NULL "
            "AND resolution_note IS NULL) OR "
            "(status = 'accepted' AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL) OR "
            "(status = 'rejected' AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL "
            "AND char_length(btrim(resolution_note)) BETWEEN 1 AND 500)",
            name="correction_resolution",
        ),
        Index("ix_correction_requests_user_created", "user_id", "created_at"),
        Index("ix_correction_requests_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"), index=True)
    field_name: Mapped[str] = mapped_column(String(32))
    claimed_value: Mapped[str] = mapped_column(String(500))
    reason: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    resolution_note: Mapped[str | None] = mapped_column(String(500))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
