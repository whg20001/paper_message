"""Add source circuit pause and recovery state.

Revision ID: 20260801_0006
Revises: 20260801_0005
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260801_0006"
down_revision: str | None = "20260801_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("source_watches", sa.Column("paused_at", sa.DateTime(timezone=True)))
    op.add_column("source_watches", sa.Column("resume_at", sa.DateTime(timezone=True)))
    op.add_column("source_watches", sa.Column("pause_reason_code", sa.String(64)))
    op.create_check_constraint(
        "source_watch_pause_resume",
        "source_watches",
        "resume_at IS NULL OR paused_at IS NOT NULL",
    )
    op.create_check_constraint(
        "source_watch_pause_reason",
        "source_watches",
        "(paused_at IS NULL AND resume_at IS NULL AND pause_reason_code IS NULL) OR "
        "(paused_at IS NOT NULL AND pause_reason_code IS NOT NULL)",
    )
    op.create_index(
        "ix_source_watches_due_state",
        "source_watches",
        ["enabled", "paused_at", "resume_at", "next_run_at"],
    )
    op.add_column(
        "source_checkpoints",
        sa.Column("last_recovered_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_column("source_checkpoints", "last_recovered_at")
    op.drop_index("ix_source_watches_due_state", table_name="source_watches")
    op.drop_constraint(
        op.f("ck_source_watches_source_watch_pause_reason"),
        "source_watches",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_source_watches_source_watch_pause_resume"),
        "source_watches",
        type_="check",
    )
    op.drop_column("source_watches", "pause_reason_code")
    op.drop_column("source_watches", "resume_at")
    op.drop_column("source_watches", "paused_at")
