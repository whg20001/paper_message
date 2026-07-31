from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Journal(Base):
    __tablename__ = "journals"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    display_name: Mapped[str] = mapped_column(String(500))
    publisher: Mapped[str | None] = mapped_column(String(500), nullable=True)
    canonical_issn: Mapped[str] = mapped_column(String(9), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class JournalISSN(Base):
    __tablename__ = "journal_issns"

    issn: Mapped[str] = mapped_column(String(9), primary_key=True)
    journal_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("journals.id", ondelete="CASCADE"), index=True
    )
    media_type: Mapped[str] = mapped_column(String(16), default="unknown")
    source: Mapped[str] = mapped_column(String(32), default="crossref")
