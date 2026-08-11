"""Add arXiv preprint discovery, revisions, and publication relations.

Revision ID: 20260801_0004
Revises: 20260801_0003
Create Date: 2026-08-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260801_0004"
down_revision: str | None = "20260801_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("subscription_type", sa.String(16), server_default="journal", nullable=False),
    )
    op.create_check_constraint(
        "subscription_type",
        "subscriptions",
        "subscription_type IN ('journal', 'preprint')",
    )

    op.alter_column("source_watches", "journal_id", existing_type=sa.BigInteger(), nullable=True)
    op.create_check_constraint(
        "source_watch_scope",
        "source_watches",
        "(watch_type = 'journal' AND journal_id IS NOT NULL) OR "
        "(watch_type = 'category' AND journal_id IS NULL)",
    )
    op.create_check_constraint(
        "source_watch_platform",
        "source_watches",
        "(watch_type = 'journal' AND source_platform IN ('crossref', 'openalex')) OR "
        "(watch_type = 'category' AND source_platform = 'arxiv')",
    )

    op.add_column("source_checkpoints", sa.Column("high_water_oai_date", sa.Date(), nullable=True))
    op.add_column("source_checkpoints", sa.Column("pending_oai_end_date", sa.Date(), nullable=True))

    op.add_column(
        "papers",
        sa.Column("record_kind", sa.String(32), server_default="unknown", nullable=False),
    )
    op.add_column(
        "papers", sa.Column("first_submitted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "papers", sa.Column("latest_revision_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        "paper_record_kind",
        "papers",
        "record_kind IN ('unknown', 'journal_article', 'preprint')",
    )
    op.execute(
        "UPDATE papers SET record_kind = 'journal_article' "
        "WHERE work_type = 'journal-article' AND EXISTS ("
        "SELECT 1 FROM paper_source_records psr "
        "WHERE psr.paper_id = papers.id AND psr.source_platform = 'crossref')"
    )

    op.add_column(
        "paper_source_records",
        sa.Column("source_status", sa.String(16), server_default="active", nullable=False),
    )
    op.create_check_constraint(
        "paper_source_status",
        "paper_source_records",
        "source_status IN ('active', 'deleted')",
    )

    op.add_column("taxonomy_nodes", sa.Column("catalog_version", sa.String(64), nullable=True))
    op.add_column(
        "taxonomy_nodes",
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.drop_constraint(op.f("ck_taxonomy_nodes_node_type"), "taxonomy_nodes", type_="check")
    op.create_check_constraint(
        "node_type",
        "taxonomy_nodes",
        "node_type IN ('domain', 'field', 'subfield', 'topic', 'group', 'archive', 'category')",
    )

    op.create_table(
        "paper_versions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("version_label", sa.String(32), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "version_number > 0", name=op.f("ck_paper_versions_paper_version_positive")
        ),
        sa.CheckConstraint(
            "source_platform = 'arxiv'", name=op.f("ck_paper_versions_paper_version_source")
        ),
        sa.ForeignKeyConstraint(
            ["paper_id"],
            ["papers.id"],
            name=op.f("fk_paper_versions_paper_id_papers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paper_versions")),
        sa.UniqueConstraint(
            "paper_id", "source_platform", "version_number", name="uq_paper_version_number"
        ),
        sa.UniqueConstraint(
            "paper_id", "source_platform", "version_label", name="uq_paper_version_label"
        ),
    )
    op.create_index(op.f("ix_paper_versions_paper_id"), "paper_versions", ["paper_id"])
    op.create_index(
        "ix_paper_versions_paper_id_version_number",
        "paper_versions",
        ["paper_id", "version_number"],
    )

    op.create_table(
        "paper_relations",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("from_paper_id", sa.BigInteger(), nullable=False),
        sa.Column("to_paper_id", sa.BigInteger(), nullable=False),
        sa.Column("relation_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "from_paper_id <> to_paper_id",
            name=op.f("ck_paper_relations_paper_relation_not_self"),
        ),
        sa.CheckConstraint(
            "relation_type = 'published_as'",
            name=op.f("ck_paper_relations_paper_relation_type"),
        ),
        sa.CheckConstraint(
            "status IN ('candidate', 'confirmed')",
            name=op.f("ck_paper_relations_paper_relation_status"),
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_paper_relations_paper_relation_confidence"),
        ),
        sa.ForeignKeyConstraint(
            ["from_paper_id"],
            ["papers.id"],
            name=op.f("fk_paper_relations_from_paper_id_papers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["to_paper_id"],
            ["papers.id"],
            name=op.f("fk_paper_relations_to_paper_id_papers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paper_relations")),
        sa.UniqueConstraint(
            "from_paper_id", "to_paper_id", "relation_type", name="uq_paper_relation_identity"
        ),
    )
    op.create_index(op.f("ix_paper_relations_from_paper_id"), "paper_relations", ["from_paper_id"])
    op.create_index(op.f("ix_paper_relations_to_paper_id"), "paper_relations", ["to_paper_id"])
    op.create_index(op.f("ix_paper_relations_status"), "paper_relations", ["status"])

    op.add_column("feed_items", sa.Column("paper_version_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_feed_items_paper_version_id_paper_versions"),
        "feed_items",
        "paper_versions",
        ["paper_version_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_feed_items_paper_version_id"), "feed_items", ["paper_version_id"])

    # The matcher version changes in this release. Invalidate only each subscription's
    # current local-date feed so the worker recomputes matches before rematerializing it;
    # historical snapshots remain immutable.
    op.execute(
        "UPDATE daily_feeds AS df "
        "SET status = 'building', materialized_at = NULL, "
        "last_error_code = NULL, last_error_message = NULL "
        "FROM subscriptions AS s "
        "WHERE s.id = df.subscription_id "
        "AND df.feed_date = timezone(s.timezone, CURRENT_TIMESTAMP)::date "
        "AND df.classifier_version <> 'ruleset-2026-08-01-v2'"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_feed_items_paper_version_id"), table_name="feed_items")
    op.drop_constraint(
        op.f("fk_feed_items_paper_version_id_paper_versions"),
        "feed_items",
        type_="foreignkey",
    )
    op.drop_column("feed_items", "paper_version_id")

    op.execute("DELETE FROM subscriptions WHERE subscription_type = 'preprint'")
    op.execute("DELETE FROM source_watches WHERE source_platform = 'arxiv'")
    op.execute("DELETE FROM paper_topics WHERE source_platform = 'arxiv'")
    op.execute("DELETE FROM paper_keywords WHERE source_platform = 'arxiv'")
    op.execute("DELETE FROM paper_authors WHERE source_platform = 'arxiv'")
    op.execute("DELETE FROM paper_source_records WHERE source_platform = 'arxiv'")
    op.execute("DELETE FROM paper_identifiers WHERE scheme = 'arxiv'")
    op.execute("DELETE FROM papers WHERE record_kind = 'preprint'")

    op.drop_index(op.f("ix_paper_relations_status"), table_name="paper_relations")
    op.drop_index(op.f("ix_paper_relations_to_paper_id"), table_name="paper_relations")
    op.drop_index(op.f("ix_paper_relations_from_paper_id"), table_name="paper_relations")
    op.drop_table("paper_relations")
    op.drop_index("ix_paper_versions_paper_id_version_number", table_name="paper_versions")
    op.drop_index(op.f("ix_paper_versions_paper_id"), table_name="paper_versions")
    op.drop_table("paper_versions")

    op.execute(
        "DELETE FROM taxonomy_nodes WHERE source_platform = 'arxiv' AND node_type = 'category'"
    )
    op.execute(
        "DELETE FROM taxonomy_nodes WHERE source_platform = 'arxiv' AND node_type = 'archive'"
    )
    op.execute("DELETE FROM taxonomy_nodes WHERE source_platform = 'arxiv' AND node_type = 'group'")
    op.drop_constraint(op.f("ck_taxonomy_nodes_node_type"), "taxonomy_nodes", type_="check")
    op.create_check_constraint(
        "node_type", "taxonomy_nodes", "node_type IN ('domain', 'field', 'subfield', 'topic')"
    )
    op.drop_column("taxonomy_nodes", "active")
    op.drop_column("taxonomy_nodes", "catalog_version")

    op.drop_constraint(
        op.f("ck_paper_source_records_paper_source_status"),
        "paper_source_records",
        type_="check",
    )
    op.drop_column("paper_source_records", "source_status")

    op.drop_constraint(op.f("ck_papers_paper_record_kind"), "papers", type_="check")
    op.drop_column("papers", "latest_revision_at")
    op.drop_column("papers", "first_submitted_at")
    op.drop_column("papers", "record_kind")

    op.drop_column("source_checkpoints", "pending_oai_end_date")
    op.drop_column("source_checkpoints", "high_water_oai_date")

    op.drop_constraint(
        op.f("ck_source_watches_source_watch_platform"), "source_watches", type_="check"
    )
    op.drop_constraint(
        op.f("ck_source_watches_source_watch_scope"), "source_watches", type_="check"
    )
    op.alter_column("source_watches", "journal_id", existing_type=sa.BigInteger(), nullable=False)

    op.drop_constraint(op.f("ck_subscriptions_subscription_type"), "subscriptions", type_="check")
    op.drop_column("subscriptions", "subscription_type")
