from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Paper(Base):
    __tablename__ = "papers"
    __table_args__ = (
        CheckConstraint(
            "record_kind IN ('unknown', 'journal_article', 'preprint')",
            name="paper_record_kind",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    doi: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    title: Mapped[str] = mapped_column(Text)
    normalized_title: Mapped[str] = mapped_column(Text, index=True)
    journal_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("journals.id", ondelete="SET NULL"), index=True
    )
    container_title: Mapped[str | None] = mapped_column(String(500))
    work_type: Mapped[str | None] = mapped_column(String(64))
    issued_date: Mapped[str | None] = mapped_column(String(10))
    published_date: Mapped[str | None] = mapped_column(String(10))
    published_online_date: Mapped[str | None] = mapped_column(String(10))
    published_print_date: Mapped[str | None] = mapped_column(String(10))
    volume: Mapped[str | None] = mapped_column(String(64))
    issue: Mapped[str | None] = mapped_column(String(64))
    pages: Mapped[str | None] = mapped_column(String(64))
    article_number: Mapped[str | None] = mapped_column(String(128))
    official_url: Mapped[str] = mapped_column(String(500))
    record_kind: Mapped[str] = mapped_column(
        String(32), default="unknown", server_default="unknown"
    )
    first_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latest_revision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PaperSourceRecord(Base):
    __tablename__ = "paper_source_records"
    __table_args__ = (
        UniqueConstraint(
            "source_platform", "source_record_id", name="uq_paper_source_record_identity"
        ),
        CheckConstraint("source_status IN ('active', 'deleted')", name="paper_source_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    source_platform: Mapped[str] = mapped_column(String(32))
    source_record_id: Mapped[str] = mapped_column(String(255))
    source_status: Mapped[str] = mapped_column(
        String(16), default="active", server_default="active"
    )
    raw_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_deposited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PaperAuthor(Base):
    __tablename__ = "paper_authors"
    __table_args__ = (
        UniqueConstraint(
            "paper_id", "source_platform", "author_order", name="uq_paper_author_source_order"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    author_order: Mapped[int] = mapped_column(Integer)
    source_platform: Mapped[str] = mapped_column(String(32), default="crossref")
    given_name: Mapped[str | None] = mapped_column(String(255))
    family_name: Mapped[str | None] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(500))
    orcid: Mapped[str | None] = mapped_column(String(64))
    affiliation: Mapped[str | None] = mapped_column(String(500))


class PaperKeyword(Base):
    __tablename__ = "paper_keywords"
    __table_args__ = (
        UniqueConstraint(
            "paper_id",
            "normalized_value",
            "keyword_type",
            "source_platform",
            name="uq_paper_keyword_identity",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    value: Mapped[str] = mapped_column(String(500))
    normalized_value: Mapped[str] = mapped_column(String(500))
    keyword_type: Mapped[str] = mapped_column(String(32), default="subject")
    source_platform: Mapped[str] = mapped_column(String(32), default="crossref")
