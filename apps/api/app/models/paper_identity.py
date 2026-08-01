from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class JournalSourceIdentifier(Base):
    __tablename__ = "journal_source_identifiers"
    __table_args__ = (
        UniqueConstraint("journal_id", "source_platform", name="uq_journal_source_platform"),
        UniqueConstraint("source_platform", "source_id", name="uq_journal_source_identifier"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    journal_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("journals.id", ondelete="CASCADE"), index=True
    )
    source_platform: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[str] = mapped_column(String(255))
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PaperIdentifier(Base):
    __tablename__ = "paper_identifiers"
    __table_args__ = (
        UniqueConstraint("scheme", "normalized_value", name="uq_paper_identifier_identity"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    scheme: Mapped[str] = mapped_column(String(32))
    normalized_value: Mapped[str] = mapped_column(String(255))
    source_platform: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaperIdAlias(Base):
    __tablename__ = "paper_id_aliases"

    old_paper_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    canonical_paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
