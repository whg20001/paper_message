import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DailyFeed(Base):
    __tablename__ = "daily_feeds"
    __table_args__ = (UniqueConstraint("subscription_id", "feed_date", name="uq_daily_feed_date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True
    )
    feed_date: Mapped[date] = mapped_column(Date)
    timezone: Mapped[str] = mapped_column(String(64))
    filter_version: Mapped[int] = mapped_column(Integer)
    classifier_version: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    materialized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    last_error_message: Mapped[str | None] = mapped_column(String(255))


class FeedItem(Base):
    __tablename__ = "feed_items"
    __table_args__ = (
        UniqueConstraint("daily_feed_id", "paper_id", name="uq_feed_item_paper"),
        UniqueConstraint("daily_feed_id", "rank", name="uq_feed_item_rank"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    daily_feed_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("daily_feeds.id", ondelete="CASCADE"), index=True
    )
    paper_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("papers.id", ondelete="CASCADE"), index=True
    )
    paper_version_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("paper_versions.id", ondelete="SET NULL"), index=True
    )
    rank: Mapped[int] = mapped_column(Integer)
    score: Mapped[int] = mapped_column(Integer)
    reason_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
