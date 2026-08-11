"""Add preprint matching mode and invalidate current feeds for classifier v3.

Revision ID: 20260801_0005
Revises: 20260801_0004
Create Date: 2026-08-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260801_0005"
down_revision: str | None = "20260801_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("match_mode", sa.String(16), server_default="broad", nullable=False),
    )
    op.create_check_constraint(
        "subscription_match_mode",
        "subscriptions",
        "match_mode IN ('broad', 'focused')",
    )
    op.create_check_constraint(
        "subscription_match_mode_scope",
        "subscriptions",
        "(subscription_type = 'preprint') OR (match_mode = 'broad')",
    )
    op.execute(
        "UPDATE daily_feeds AS df "
        "SET status = 'building', materialized_at = NULL, "
        "last_error_code = NULL, last_error_message = NULL "
        "FROM subscriptions AS s "
        "WHERE s.id = df.subscription_id "
        "AND df.feed_date = timezone(s.timezone, CURRENT_TIMESTAMP)::date "
        "AND df.classifier_version <> 'ruleset-2026-08-01-v3'"
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_subscriptions_subscription_match_mode_scope"),
        "subscriptions",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_subscriptions_subscription_match_mode"),
        "subscriptions",
        type_="check",
    )
    op.drop_column("subscriptions", "match_mode")
