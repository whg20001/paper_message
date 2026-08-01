"""Add OpenAlex evidence, matching and materialized feeds.

Revision ID: 20260801_0003
Revises: 20260731_0002
Create Date: 2026-08-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260801_0003"
down_revision: str | None = "20260731_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("timezone", sa.String(64), server_default="UTC", nullable=False),
    )
    op.add_column(
        "subscriptions",
        sa.Column("daily_item_limit", sa.Integer(), server_default="20", nullable=False),
    )
    op.add_column(
        "subscriptions",
        sa.Column("filter_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "subscriptions",
        sa.Column(
            "configuration_status",
            sa.String(16),
            server_default="needs_filters",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "daily_item_limit_range", "subscriptions", "daily_item_limit BETWEEN 1 AND 50"
    )
    op.create_check_constraint(
        "configuration_status",
        "subscriptions",
        "configuration_status IN ('needs_filters', 'ready')",
    )

    op.add_column(
        "source_watches",
        sa.Column("preview_lease_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.alter_column(
        "source_checkpoints",
        "high_water_updated_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
    )
    op.add_column(
        "source_checkpoints", sa.Column("high_water_publication_date", sa.Date(), nullable=True)
    )
    op.add_column(
        "source_checkpoints", sa.Column("pending_publication_start", sa.Date(), nullable=True)
    )
    op.add_column(
        "source_checkpoints", sa.Column("pending_publication_end", sa.Date(), nullable=True)
    )
    op.add_column(
        "source_checkpoints",
        sa.Column("bootstrap_complete", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "source_checkpoints",
        sa.Column("last_rescan_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "publication_pending_pair",
        "source_checkpoints",
        "(pending_publication_start IS NULL) = (pending_publication_end IS NULL)",
    )

    op.add_column(
        "paper_source_records",
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "paper_authors",
        sa.Column("source_platform", sa.String(32), server_default="crossref", nullable=False),
    )
    op.drop_constraint("uq_paper_author_order", "paper_authors", type_="unique")
    op.create_unique_constraint(
        "uq_paper_author_source_order",
        "paper_authors",
        ["paper_id", "source_platform", "author_order"],
    )

    op.create_table(
        "journal_source_identifiers",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("journal_id", sa.BigInteger(), nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.Column("source_id", sa.String(255), nullable=False),
        sa.Column(
            "retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["journal_id"], ["journals.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("journal_id", "source_platform", name="uq_journal_source_platform"),
        sa.UniqueConstraint("source_platform", "source_id", name="uq_journal_source_identifier"),
    )
    op.create_index(
        op.f("ix_journal_source_identifiers_journal_id"),
        "journal_source_identifiers",
        ["journal_id"],
    )

    op.create_table(
        "paper_identifiers",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("scheme", sa.String(32), nullable=False),
        sa.Column("normalized_value", sa.String(255), nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scheme", "normalized_value", name="uq_paper_identifier_identity"),
    )
    op.create_index(op.f("ix_paper_identifiers_paper_id"), "paper_identifiers", ["paper_id"])
    op.execute(
        "INSERT INTO paper_identifiers "
        "(paper_id, scheme, normalized_value, source_platform) "
        "SELECT id, 'doi', doi, 'crossref' FROM papers WHERE doi IS NOT NULL"
    )

    op.create_table(
        "paper_id_aliases",
        sa.Column("old_paper_id", sa.BigInteger(), nullable=False, autoincrement=False),
        sa.Column("canonical_paper_id", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["canonical_paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("old_paper_id"),
    )
    op.create_index(
        op.f("ix_paper_id_aliases_canonical_paper_id"),
        "paper_id_aliases",
        ["canonical_paper_id"],
    )

    op.create_table(
        "taxonomy_nodes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.Column("node_type", sa.String(16), nullable=False),
        sa.Column("source_id", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(500), nullable=False),
        sa.Column("parent_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "node_type IN ('domain', 'field', 'subfield', 'topic')",
            name=op.f("ck_taxonomy_nodes_node_type"),
        ),
        sa.ForeignKeyConstraint(["parent_id"], ["taxonomy_nodes.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_platform", "node_type", "source_id", name="uq_taxonomy_node_identity"
        ),
    )
    op.create_index(op.f("ix_taxonomy_nodes_parent_id"), "taxonomy_nodes", ["parent_id"])

    op.create_table(
        "paper_topics",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("taxonomy_node_id", sa.BigInteger(), nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column(
            "retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["taxonomy_node_id"], ["taxonomy_nodes.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "paper_id", "taxonomy_node_id", "source_platform", name="uq_paper_topic_identity"
        ),
    )
    op.create_index(op.f("ix_paper_topics_paper_id"), "paper_topics", ["paper_id"])
    op.create_index(op.f("ix_paper_topics_taxonomy_node_id"), "paper_topics", ["taxonomy_node_id"])

    op.create_table(
        "subscription_filters",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filter_type", sa.String(32), nullable=False),
        sa.Column("raw_value", sa.String(100), nullable=False),
        sa.Column("normalized_value", sa.String(100), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "filter_type IN ('include_keyword', 'exclude_keyword')",
            name=op.f("ck_subscription_filters_filter_type"),
        ),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "subscription_id", "filter_type", "normalized_value", name="uq_subscription_filter"
        ),
    )
    op.create_index(
        op.f("ix_subscription_filters_subscription_id"),
        "subscription_filters",
        ["subscription_id"],
    )

    op.create_table(
        "subscription_taxonomy_filters",
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("taxonomy_node_id", sa.BigInteger(), nullable=False),
        sa.Column("display_name_snapshot", sa.String(500), nullable=False),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["taxonomy_node_id"], ["taxonomy_nodes.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("subscription_id", "taxonomy_node_id"),
    )

    op.create_table(
        "subscription_matches",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("filter_version", sa.Integer(), nullable=False),
        sa.Column("classifier_version", sa.String(64), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("matched_rules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "evaluated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "subscription_id",
            "paper_id",
            "filter_version",
            "classifier_version",
            name="uq_subscription_match_version",
        ),
    )
    op.create_index(
        op.f("ix_subscription_matches_subscription_id"),
        "subscription_matches",
        ["subscription_id"],
    )
    op.create_index(op.f("ix_subscription_matches_paper_id"), "subscription_matches", ["paper_id"])

    op.create_table(
        "daily_feeds",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("feed_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("filter_version", sa.Integer(), nullable=False),
        sa.Column("classifier_version", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("materialized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.Column("last_error_message", sa.String(255), nullable=True),
        sa.CheckConstraint(
            "status IN ('building', 'ready', 'failed')",
            name=op.f("ck_daily_feeds_status"),
        ),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id", "feed_date", name="uq_daily_feed_date"),
    )
    op.create_index(op.f("ix_daily_feeds_subscription_id"), "daily_feeds", ["subscription_id"])

    op.create_table(
        "feed_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("daily_feed_id", sa.BigInteger(), nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("reason_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["daily_feed_id"], ["daily_feeds.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("daily_feed_id", "paper_id", name="uq_feed_item_paper"),
        sa.UniqueConstraint("daily_feed_id", "rank", name="uq_feed_item_rank"),
    )
    op.create_index(op.f("ix_feed_items_daily_feed_id"), "feed_items", ["daily_feed_id"])
    op.create_index(op.f("ix_feed_items_paper_id"), "feed_items", ["paper_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_feed_items_paper_id"), table_name="feed_items")
    op.drop_index(op.f("ix_feed_items_daily_feed_id"), table_name="feed_items")
    op.drop_table("feed_items")
    op.drop_index(op.f("ix_daily_feeds_subscription_id"), table_name="daily_feeds")
    op.drop_table("daily_feeds")
    op.drop_index(op.f("ix_subscription_matches_paper_id"), table_name="subscription_matches")
    op.drop_index(
        op.f("ix_subscription_matches_subscription_id"), table_name="subscription_matches"
    )
    op.drop_table("subscription_matches")
    op.drop_table("subscription_taxonomy_filters")
    op.drop_index(
        op.f("ix_subscription_filters_subscription_id"), table_name="subscription_filters"
    )
    op.drop_table("subscription_filters")
    op.drop_index(op.f("ix_paper_topics_taxonomy_node_id"), table_name="paper_topics")
    op.drop_index(op.f("ix_paper_topics_paper_id"), table_name="paper_topics")
    op.drop_table("paper_topics")
    op.drop_index(op.f("ix_taxonomy_nodes_parent_id"), table_name="taxonomy_nodes")
    op.drop_table("taxonomy_nodes")
    op.drop_index(op.f("ix_paper_id_aliases_canonical_paper_id"), table_name="paper_id_aliases")
    op.drop_table("paper_id_aliases")
    op.drop_index(op.f("ix_paper_identifiers_paper_id"), table_name="paper_identifiers")
    op.drop_table("paper_identifiers")
    op.drop_index(
        op.f("ix_journal_source_identifiers_journal_id"),
        table_name="journal_source_identifiers",
    )
    op.drop_table("journal_source_identifiers")

    op.execute(
        "DELETE FROM subscription_watches USING source_watches "
        "WHERE subscription_watches.source_watch_id = source_watches.id "
        "AND source_watches.source_platform = 'openalex'"
    )
    op.execute("DELETE FROM source_watches WHERE source_platform = 'openalex'")
    op.execute("DELETE FROM subscription_sources WHERE source_platform = 'openalex'")
    op.execute("DELETE FROM paper_keywords WHERE source_platform = 'openalex'")
    op.execute("DELETE FROM paper_authors WHERE source_platform = 'openalex'")
    op.execute("DELETE FROM paper_source_records WHERE source_platform = 'openalex'")
    op.execute("DELETE FROM papers WHERE doi IS NULL")

    op.drop_constraint("uq_paper_author_source_order", "paper_authors", type_="unique")
    op.create_unique_constraint(
        "uq_paper_author_order", "paper_authors", ["paper_id", "author_order"]
    )
    op.drop_column("paper_authors", "source_platform")
    op.drop_column("paper_source_records", "source_updated_at")

    op.drop_constraint(
        op.f("ck_source_checkpoints_publication_pending_pair"),
        "source_checkpoints",
        type_="check",
    )
    op.drop_column("source_checkpoints", "last_rescan_at")
    op.drop_column("source_checkpoints", "bootstrap_complete")
    op.drop_column("source_checkpoints", "pending_publication_end")
    op.drop_column("source_checkpoints", "pending_publication_start")
    op.drop_column("source_checkpoints", "high_water_publication_date")
    op.execute(
        "UPDATE source_checkpoints SET high_water_updated_at = now() "
        "WHERE high_water_updated_at IS NULL"
    )
    op.alter_column(
        "source_checkpoints",
        "high_water_updated_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )
    op.drop_column("source_watches", "preview_lease_until")

    op.drop_constraint(
        op.f("ck_subscriptions_configuration_status"), "subscriptions", type_="check"
    )
    op.drop_constraint(
        op.f("ck_subscriptions_daily_item_limit_range"), "subscriptions", type_="check"
    )
    op.drop_column("subscriptions", "configuration_status")
    op.drop_column("subscriptions", "filter_version")
    op.drop_column("subscriptions", "daily_item_limit")
    op.drop_column("subscriptions", "timezone")
