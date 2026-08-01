import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SubscriptionFilter(Base):
    __tablename__ = "subscription_filters"
    __table_args__ = (
        UniqueConstraint(
            "subscription_id", "filter_type", "normalized_value", name="uq_subscription_filter"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True
    )
    filter_type: Mapped[str] = mapped_column(String(32))
    raw_value: Mapped[str] = mapped_column(String(100))
    normalized_value: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SubscriptionTaxonomyFilter(Base):
    __tablename__ = "subscription_taxonomy_filters"

    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    taxonomy_node_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("taxonomy_nodes.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    display_name_snapshot: Mapped[str] = mapped_column(String(500))
