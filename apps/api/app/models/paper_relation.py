from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PaperRelation(Base):
    __tablename__ = "paper_relations"
    __table_args__ = (
        UniqueConstraint(
            "from_paper_id", "to_paper_id", "relation_type", name="uq_paper_relation_identity"
        ),
        CheckConstraint("from_paper_id <> to_paper_id", name="paper_relation_not_self"),
        CheckConstraint("relation_type = 'published_as'", name="paper_relation_type"),
        CheckConstraint("status IN ('candidate', 'confirmed')", name="paper_relation_status"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="paper_relation_confidence"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    from_paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    to_paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    relation_type: Mapped[str] = mapped_column(String(32), default="published_as")
    status: Mapped[str] = mapped_column(String(16), index=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
