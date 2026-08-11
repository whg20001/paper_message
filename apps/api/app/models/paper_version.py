from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PaperVersion(Base):
    __tablename__ = "paper_versions"
    __table_args__ = (
        UniqueConstraint(
            "paper_id", "source_platform", "version_number", name="uq_paper_version_number"
        ),
        UniqueConstraint(
            "paper_id", "source_platform", "version_label", name="uq_paper_version_label"
        ),
        CheckConstraint("version_number > 0", name="paper_version_positive"),
        CheckConstraint("source_platform = 'arxiv'", name="paper_version_source"),
        Index("ix_paper_versions_paper_id_version_number", "paper_id", "version_number"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    source_platform: Mapped[str] = mapped_column(String(32), default="arxiv")
    version_number: Mapped[int] = mapped_column(Integer)
    version_label: Mapped[str] = mapped_column(String(32))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
