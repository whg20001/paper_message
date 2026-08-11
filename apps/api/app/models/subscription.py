import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint("subscription_type IN ('journal', 'preprint')", name="subscription_type"),
        CheckConstraint("match_mode IN ('broad', 'focused')", name="subscription_match_mode"),
        CheckConstraint(
            "(subscription_type = 'preprint') OR (match_mode = 'broad')",
            name="subscription_match_mode_scope",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    subscription_type: Mapped[str] = mapped_column(
        String(16), default="journal", server_default="journal"
    )
    match_mode: Mapped[str] = mapped_column(String(16), default="broad", server_default="broad")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    daily_item_limit: Mapped[int] = mapped_column(Integer, default=20, server_default="20")
    filter_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    configuration_status: Mapped[str] = mapped_column(
        String(16), default="needs_filters", server_default="needs_filters"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SubscriptionSource(Base):
    __tablename__ = "subscription_sources"

    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    source_platform: Mapped[str] = mapped_column(String(32), primary_key=True)


class SubscriptionJournal(Base):
    __tablename__ = "subscription_journals"

    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    journal_id: Mapped[int] = mapped_column(
        ForeignKey("journals.id", ondelete="CASCADE"), primary_key=True
    )
