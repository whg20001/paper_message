"""Add Phase 01 authentication, subscription, watch and Crossref paper schema.

Revision ID: 20260731_0002
Revises: 20260731_0001
Create Date: 2026-07-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260731_0002"
down_revision: str | None = "20260731_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user_sessions", sa.Column("csrf_token_hash", sa.String(64), nullable=True))
    op.add_column(
        "user_sessions", sa.Column("idle_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "user_sessions", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute(
        "UPDATE user_sessions SET csrf_token_hash = repeat('0', 64), "
        "idle_expires_at = expires_at, last_seen_at = created_at, "
        "revoked_at = COALESCE(revoked_at, now())"
    )
    op.alter_column("user_sessions", "csrf_token_hash", nullable=False)
    op.alter_column("user_sessions", "idle_expires_at", nullable=False)
    op.alter_column("user_sessions", "last_seen_at", nullable=False)
    op.create_index(op.f("ix_user_sessions_idle_expires_at"), "user_sessions", ["idle_expires_at"])

    op.create_table(
        "journals",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("display_name", sa.String(500), nullable=False),
        sa.Column("publisher", sa.String(500), nullable=True),
        sa.Column("canonical_issn", sa.String(9), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_journals")),
        sa.UniqueConstraint("canonical_issn", name=op.f("uq_journals_canonical_issn")),
    )
    op.create_table(
        "journal_issns",
        sa.Column("issn", sa.String(9), nullable=False),
        sa.Column("journal_id", sa.BigInteger(), nullable=False),
        sa.Column("media_type", sa.String(16), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.CheckConstraint(
            "media_type IN ('print', 'electronic', 'unknown')",
            name=op.f("ck_journal_issns_media_type"),
        ),
        sa.ForeignKeyConstraint(
            ["journal_id"],
            ["journals.id"],
            name=op.f("fk_journal_issns_journal_id_journals"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("issn", name=op.f("pk_journal_issns")),
    )
    op.create_index(op.f("ix_journal_issns_journal_id"), "journal_issns", ["journal_id"])

    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_subscriptions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subscriptions")),
    )
    op.create_index(op.f("ix_subscriptions_user_id"), "subscriptions", ["user_id"])
    op.create_table(
        "subscription_sources",
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["subscriptions.id"],
            name=op.f("fk_subscription_sources_subscription_id_subscriptions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "subscription_id", "source_platform", name=op.f("pk_subscription_sources")
        ),
    )
    op.create_table(
        "subscription_journals",
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("journal_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["subscriptions.id"],
            name=op.f("fk_subscription_journals_subscription_id_subscriptions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["journal_id"],
            ["journals.id"],
            name=op.f("fk_subscription_journals_journal_id_journals"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "subscription_id", "journal_id", name=op.f("pk_subscription_journals")
        ),
    )

    op.create_table(
        "source_watches",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.Column("watch_type", sa.String(32), nullable=False),
        sa.Column("condition_key", sa.String(255), nullable=False),
        sa.Column("journal_id", sa.BigInteger(), nullable=False),
        sa.Column("poll_interval_seconds", sa.Integer(), server_default="3600", nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["journal_id"],
            ["journals.id"],
            name=op.f("fk_source_watches_journal_id_journals"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_watches")),
        sa.UniqueConstraint(
            "source_platform", "watch_type", "condition_key", name="uq_source_watch_identity"
        ),
    )
    op.create_index(op.f("ix_source_watches_journal_id"), "source_watches", ["journal_id"])
    op.create_index(op.f("ix_source_watches_next_run_at"), "source_watches", ["next_run_at"])
    op.create_table(
        "subscription_watches",
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_watch_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["subscriptions.id"],
            name=op.f("fk_subscription_watches_subscription_id_subscriptions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_watch_id"],
            ["source_watches.id"],
            name=op.f("fk_subscription_watches_source_watch_id_source_watches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "subscription_id", "source_watch_id", name=op.f("pk_subscription_watches")
        ),
    )
    op.create_table(
        "source_checkpoints",
        sa.Column("source_watch_id", sa.BigInteger(), nullable=False),
        sa.Column("high_water_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pending_window_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consecutive_errors", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.Column("last_error_message", sa.String(255), nullable=True),
        sa.ForeignKeyConstraint(
            ["source_watch_id"],
            ["source_watches.id"],
            name=op.f("fk_source_checkpoints_source_watch_id_source_watches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("source_watch_id", name=op.f("pk_source_checkpoints")),
    )

    op.create_table(
        "papers",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("doi", sa.String(255), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("normalized_title", sa.Text(), nullable=False),
        sa.Column("journal_id", sa.BigInteger(), nullable=True),
        sa.Column("container_title", sa.String(500), nullable=True),
        sa.Column("work_type", sa.String(64), nullable=True),
        sa.Column("issued_date", sa.String(10), nullable=True),
        sa.Column("published_date", sa.String(10), nullable=True),
        sa.Column("published_online_date", sa.String(10), nullable=True),
        sa.Column("published_print_date", sa.String(10), nullable=True),
        sa.Column("volume", sa.String(64), nullable=True),
        sa.Column("issue", sa.String(64), nullable=True),
        sa.Column("pages", sa.String(64), nullable=True),
        sa.Column("article_number", sa.String(128), nullable=True),
        sa.Column("official_url", sa.String(500), nullable=False),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_verified_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["journal_id"],
            ["journals.id"],
            name=op.f("fk_papers_journal_id_journals"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_papers")),
    )
    op.create_index(op.f("ix_papers_doi"), "papers", ["doi"], unique=True)
    op.create_index(op.f("ix_papers_journal_id"), "papers", ["journal_id"])
    op.create_index(op.f("ix_papers_normalized_title"), "papers", ["normalized_title"])
    op.create_table(
        "paper_source_records",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.Column("source_record_id", sa.String(255), nullable=False),
        sa.Column("raw_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_deposited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["paper_id"],
            ["papers.id"],
            name=op.f("fk_paper_source_records_paper_id_papers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paper_source_records")),
        sa.UniqueConstraint(
            "source_platform", "source_record_id", name="uq_paper_source_record_identity"
        ),
    )
    op.create_index(op.f("ix_paper_source_records_paper_id"), "paper_source_records", ["paper_id"])
    op.create_table(
        "paper_authors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("author_order", sa.Integer(), nullable=False),
        sa.Column("given_name", sa.String(255), nullable=True),
        sa.Column("family_name", sa.String(255), nullable=True),
        sa.Column("display_name", sa.String(500), nullable=False),
        sa.Column("orcid", sa.String(64), nullable=True),
        sa.Column("affiliation", sa.String(500), nullable=True),
        sa.ForeignKeyConstraint(
            ["paper_id"],
            ["papers.id"],
            name=op.f("fk_paper_authors_paper_id_papers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paper_authors")),
        sa.UniqueConstraint("paper_id", "author_order", name="uq_paper_author_order"),
    )
    op.create_index(op.f("ix_paper_authors_paper_id"), "paper_authors", ["paper_id"])
    op.create_table(
        "paper_keywords",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("value", sa.String(500), nullable=False),
        sa.Column("normalized_value", sa.String(500), nullable=False),
        sa.Column("keyword_type", sa.String(32), nullable=False),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.ForeignKeyConstraint(
            ["paper_id"],
            ["papers.id"],
            name=op.f("fk_paper_keywords_paper_id_papers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paper_keywords")),
        sa.UniqueConstraint(
            "paper_id",
            "normalized_value",
            "keyword_type",
            "source_platform",
            name="uq_paper_keyword_identity",
        ),
    )
    op.create_index(op.f("ix_paper_keywords_paper_id"), "paper_keywords", ["paper_id"])
    op.create_table(
        "task_failures",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_watch_id", sa.BigInteger(), nullable=True),
        sa.Column("source_record_id", sa.String(255), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=False),
        sa.Column("retryable", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("message", sa.String(255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["source_watch_id"],
            ["source_watches.id"],
            name=op.f("fk_task_failures_source_watch_id_source_watches"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_failures")),
    )
    op.create_index(op.f("ix_task_failures_source_watch_id"), "task_failures", ["source_watch_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_task_failures_source_watch_id"), table_name="task_failures")
    op.drop_table("task_failures")
    op.drop_index(op.f("ix_paper_keywords_paper_id"), table_name="paper_keywords")
    op.drop_table("paper_keywords")
    op.drop_index(op.f("ix_paper_authors_paper_id"), table_name="paper_authors")
    op.drop_table("paper_authors")
    op.drop_index(op.f("ix_paper_source_records_paper_id"), table_name="paper_source_records")
    op.drop_table("paper_source_records")
    op.drop_index(op.f("ix_papers_normalized_title"), table_name="papers")
    op.drop_index(op.f("ix_papers_journal_id"), table_name="papers")
    op.drop_index(op.f("ix_papers_doi"), table_name="papers")
    op.drop_table("papers")
    op.drop_table("source_checkpoints")
    op.drop_table("subscription_watches")
    op.drop_index(op.f("ix_source_watches_next_run_at"), table_name="source_watches")
    op.drop_index(op.f("ix_source_watches_journal_id"), table_name="source_watches")
    op.drop_table("source_watches")
    op.drop_table("subscription_journals")
    op.drop_table("subscription_sources")
    op.drop_index(op.f("ix_subscriptions_user_id"), table_name="subscriptions")
    op.drop_table("subscriptions")
    op.drop_index(op.f("ix_journal_issns_journal_id"), table_name="journal_issns")
    op.drop_table("journal_issns")
    op.drop_table("journals")
    op.drop_index(op.f("ix_user_sessions_idle_expires_at"), table_name="user_sessions")
    op.drop_column("user_sessions", "last_seen_at")
    op.drop_column("user_sessions", "idle_expires_at")
    op.drop_column("user_sessions", "csrf_token_hash")
