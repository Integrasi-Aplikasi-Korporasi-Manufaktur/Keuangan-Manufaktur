"""Checker pertama pembayaran besar yang butuh dua checker berbeda.

Revision ID: 0019_payment_first_checker
Revises: 0018_approval_requests
Create Date: 2026-12-13
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019_payment_first_checker"
down_revision = "0018_approval_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payments", sa.Column("first_checker", sa.Text(), nullable=True))
    op.add_column(
        "payments",
        sa.Column("first_approved_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("payments", "first_approved_at")
    op.drop_column("payments", "first_checker")
