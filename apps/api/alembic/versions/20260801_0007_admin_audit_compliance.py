"""Add admin audit, source recovery and correction state.

Revision ID: 20260801_0007
Revises: 20260801_0006
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260801_0007"
down_revision: str | None = "20260801_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        "user_role",
        "users",
        "role IN ('user', 'admin')",
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(32), nullable=True),
        sa.Column("target_type", sa.String(64), nullable=True),
        sa.Column("target_id", sa.String(128), nullable=True),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("request_id", sa.String(128), nullable=True),
        sa.Column("task_id", sa.String(128), nullable=True),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ip_hash", sa.String(64), nullable=True),
        sa.Column(
            "safe_details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "event_type IN ("
            "'auth.login','auth.logout','admin.access.denied',"
            "'admin.source_watch.pause','admin.source_watch.resume',"
            "'admin.source_failure.retry','admin.correction.resolve','admin.role.set',"
            "'source.recovery.dispatched','source.recovery.completed',"
            "'source.recovery.blocked','source.recovery.failed','correction.create')",
            name="audit_event_type",
        ),
        sa.CheckConstraint(
            "actor_role IS NULL OR actor_role IN ('user','admin','system')",
            name="audit_actor_role",
        ),
        sa.CheckConstraint(
            "outcome IN ('success','failure','denied','not_found','conflict',"
            "'accepted','replayed','no_op','blocked')",
            name="audit_outcome",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(safe_details) = 'object' AND octet_length(safe_details::text) <= 1024",
            name="audit_safe_details",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_event_created", "audit_logs", ["event_type", "created_at"])
    op.create_index(
        "ix_audit_logs_actor_created",
        "audit_logs",
        ["actor_user_id", "created_at"],
    )
    op.create_index(
        "ix_audit_logs_target_created",
        "audit_logs",
        ["target_type", "target_id", "created_at"],
    )

    op.create_table(
        "admin_commands",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("command_type", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(64), nullable=False),
        sa.Column("target_id", sa.String(128), nullable=False),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("result_status", sa.String(64), nullable=False),
        sa.Column("http_status", sa.SmallInteger(), nullable=False),
        sa.Column("audit_log_id", sa.BigInteger(), nullable=False),
        sa.Column("replay_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "command_type IN ('source_watch.pause','source_watch.resume',"
            "'source_failure.retry','correction.resolve')",
            name="admin_command_type",
        ),
        sa.CheckConstraint("replay_count >= 0", name="admin_command_replay_count"),
        sa.CheckConstraint("http_status BETWEEN 200 AND 599", name="admin_command_http_status"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["audit_log_id"], ["audit_logs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("actor_user_id", "idempotency_key", name="uq_admin_command_key"),
        sa.UniqueConstraint("audit_log_id", name="uq_admin_command_audit"),
    )
    op.create_index(
        "ix_admin_commands_actor_created",
        "admin_commands",
        ["actor_user_id", "created_at"],
    )

    op.create_table(
        "source_run_failures",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_watch_id", sa.BigInteger(), nullable=True),
        sa.Column("source_platform", sa.String(32), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), server_default="open", nullable=False),
        sa.Column("retryable", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("first_failed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_failed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "source_platform IN ('crossref','openalex','arxiv','unknown')",
            name="source_run_failure_platform",
        ),
        sa.CheckConstraint(
            "status IN ('open','recovery_requested','resolved')",
            name="source_run_failure_status",
        ),
        sa.CheckConstraint("attempt_count >= 1", name="source_run_failure_attempts"),
        sa.CheckConstraint(
            "(status = 'resolved' AND resolved_at IS NOT NULL) OR "
            "(status <> 'resolved' AND resolved_at IS NULL)",
            name="source_run_failure_resolution",
        ),
        sa.ForeignKeyConstraint(["source_watch_id"], ["source_watches.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_source_run_failure_unresolved_watch",
        "source_run_failures",
        ["source_watch_id"],
        unique=True,
        postgresql_where=sa.text("source_watch_id IS NOT NULL AND status <> 'resolved'"),
    )
    op.create_index(
        "ix_source_run_failures_status_time",
        "source_run_failures",
        ["status", "last_failed_at"],
    )

    op.create_table(
        "recovery_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_run_failure_id", sa.BigInteger(), nullable=False),
        sa.Column("source_watch_id", sa.BigInteger(), nullable=False),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("admin_command_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(32), server_default="pending", nullable=False),
        sa.Column("blocked_reason", sa.String(32), nullable=True),
        sa.Column("dispatch_attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_task_id", sa.String(128), nullable=True),
        sa.Column("last_dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('pending','dispatched','completed','failed','cancelled')",
            name="recovery_request_status",
        ),
        sa.CheckConstraint(
            "blocked_reason IS NULL OR blocked_reason IN "
            "('manual_pause','automatic_pause','watch_disabled','source_circuit','claim_lease')",
            name="recovery_request_blocked_reason",
        ),
        sa.CheckConstraint(
            "dispatch_attempt_count >= 0", name="recovery_request_dispatch_attempts"
        ),
        sa.CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL AND failed_at IS NULL) OR "
            "(status = 'failed' AND failed_at IS NOT NULL AND completed_at IS NULL) OR "
            "(status NOT IN ('completed','failed') AND completed_at IS NULL AND failed_at IS NULL)",
            name="recovery_request_completion",
        ),
        sa.ForeignKeyConstraint(
            ["source_run_failure_id"], ["source_run_failures.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["source_watch_id"], ["source_watches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["admin_command_id"], ["admin_commands.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("admin_command_id", name="uq_recovery_request_admin_command"),
    )
    op.create_index(
        "uq_recovery_request_active_failure",
        "recovery_requests",
        ["source_run_failure_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending','dispatched')"),
    )
    op.create_index(
        "ix_recovery_requests_status_created",
        "recovery_requests",
        ["status", "created_at"],
    )

    op.create_table(
        "correction_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("field_name", sa.String(32), nullable=False),
        sa.Column("claimed_value", sa.String(500), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(16), server_default="pending", nullable=False),
        sa.Column("resolution_note", sa.String(500), nullable=True),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "field_name IN ('title','author_name','author_affiliation','container_title',"
            "'publication_date','volume_issue_pages','identifier','other_bibliographic')",
            name="correction_field_name",
        ),
        sa.CheckConstraint("status IN ('pending','accepted','rejected')", name="correction_status"),
        sa.CheckConstraint(
            "char_length(btrim(claimed_value)) BETWEEN 1 AND 500",
            name="correction_claimed_value_length",
        ),
        sa.CheckConstraint(
            "char_length(btrim(reason)) BETWEEN 10 AND 1000",
            name="correction_reason_length",
        ),
        sa.CheckConstraint(
            "(status = 'pending' AND resolved_by IS NULL AND resolved_at IS NULL "
            "AND resolution_note IS NULL) OR "
            "(status = 'accepted' AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL) OR "
            "(status = 'rejected' AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL "
            "AND char_length(btrim(resolution_note)) BETWEEN 1 AND 500)",
            name="correction_resolution",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_correction_requests_user_created",
        "correction_requests",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_correction_requests_status_created",
        "correction_requests",
        ["status", "created_at"],
    )
    op.create_index("ix_correction_requests_paper_id", "correction_requests", ["paper_id"])


def downgrade() -> None:
    op.drop_index("ix_correction_requests_paper_id", table_name="correction_requests")
    op.drop_index("ix_correction_requests_status_created", table_name="correction_requests")
    op.drop_index("ix_correction_requests_user_created", table_name="correction_requests")
    op.drop_table("correction_requests")
    op.drop_index("ix_recovery_requests_status_created", table_name="recovery_requests")
    op.drop_index("uq_recovery_request_active_failure", table_name="recovery_requests")
    op.drop_table("recovery_requests")
    op.drop_index("ix_source_run_failures_status_time", table_name="source_run_failures")
    op.drop_index("uq_source_run_failure_unresolved_watch", table_name="source_run_failures")
    op.drop_table("source_run_failures")
    op.drop_index("ix_admin_commands_actor_created", table_name="admin_commands")
    op.drop_table("admin_commands")
    op.drop_index("ix_audit_logs_target_created", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_created", table_name="audit_logs")
    op.drop_index("ix_audit_logs_event_created", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_constraint(op.f("ck_users_user_role"), "users", type_="check")
