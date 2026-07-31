from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TaskFailure(Base):
    __tablename__ = "task_failures"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_watch_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("source_watches.id", ondelete="SET NULL"), index=True
    )
    source_record_id: Mapped[str | None] = mapped_column(String(255))
    error_code: Mapped[str] = mapped_column(String(64))
    retryable: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    attempt_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    message: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
