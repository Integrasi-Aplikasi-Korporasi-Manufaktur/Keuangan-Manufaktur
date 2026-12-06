"""CustomerAdvance dapat direfund saat SO batal pada tahap lanjut.

Revision ID: 0016_customer_advance_refunds
Revises: 0015_cost_center_cc200
Create Date: 2026-12-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0016_customer_advance_refunds"
down_revision = "0015_cost_center_cc200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "customer_advances",
        sa.Column("refunded_on", sa.Date(), nullable=True),
    )
    op.drop_constraint("ck_customer_advances_status", "customer_advances", type_="check")
    op.create_check_constraint(
        "ck_customer_advances_status",
        "customer_advances",
        "status IN ('OPEN', 'APPLIED', 'REFUNDED')",
    )
    op.create_check_constraint(
        "ck_customer_advances_refund_requires_zero_remaining",
        "customer_advances",
        "status <> 'REFUNDED' OR remaining_minor = 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_customer_advances_refund_requires_zero_remaining", "customer_advances", type_="check"
    )
    op.drop_constraint("ck_customer_advances_status", "customer_advances", type_="check")
    op.create_check_constraint(
        "ck_customer_advances_status", "customer_advances", "status IN ('OPEN', 'APPLIED')"
    )
    op.drop_column("customer_advances", "refunded_on")
