"""Penutupan periode dan pembukaan kembali dengan referensi persetujuan.

Revision ID: 0007_periods
Revises: 0006_payments
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_periods"
down_revision = "0006_payments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "period_closes",
        sa.Column("period", sa.String(length=7), primary_key=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="CLOSED"),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by", sa.Text(), nullable=True),
        sa.Column("closed_request_id", sa.Text(), nullable=True),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopened_by", sa.Text(), nullable=True),
        sa.Column("approval_ref", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('OPEN', 'CLOSED')", name="ck_period_closes_status"),
        sa.CheckConstraint("period LIKE '____-__'", name="ck_period_closes_period"),
    )


def downgrade() -> None:
    op.drop_table("period_closes")
