"""Skema awal: jurnal dan audit log.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "journal_entries",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("period", sa.String(length=7), nullable=False),
        sa.Column("posted_on", sa.Date(), nullable=False),
        sa.Column("memo", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("period LIKE '____-__'", name="ck_journal_entries_period"),
    )
    op.create_index("idx_journal_entries_period", "journal_entries", ["period"])

    op.create_table(
        "journal_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "entry_id",
            sa.BigInteger(),
            sa.ForeignKey("journal_entries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("account", sa.Text(), nullable=False),
        sa.Column("debit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("credit_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.CheckConstraint("debit_minor >= 0", name="ck_journal_lines_debit_non_negative"),
        sa.CheckConstraint("credit_minor >= 0", name="ck_journal_lines_credit_non_negative"),
        sa.CheckConstraint(
            "NOT (debit_minor > 0 AND credit_minor > 0)", name="ck_journal_lines_one_side"
        ),
    )
    op.create_index("idx_journal_lines_entry", "journal_lines", ["entry_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("who", sa.Text(), nullable=False),
        sa.Column("what", sa.Text(), nullable=False),
        sa.Column("before_json", sa.Text(), nullable=False),
        sa.Column("after_json", sa.Text(), nullable=False),
        sa.Column("request_id", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_audit_events_request_id", "audit_events", ["request_id"])
    op.create_index("idx_audit_events_created_at", "audit_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("idx_audit_events_created_at", table_name="audit_events")
    op.drop_index("idx_audit_events_request_id", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("idx_journal_lines_entry", table_name="journal_lines")
    op.drop_table("journal_lines")
    op.drop_index("idx_journal_entries_period", table_name="journal_entries")
    op.drop_table("journal_entries")
