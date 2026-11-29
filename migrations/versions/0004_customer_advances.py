"""CustomerAdvance sebagai liabilitas dan sumber kredit.

Revision ID: 0004_customer_advances
Revises: 0003_invoices
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_customer_advances"
down_revision = "0003_invoices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "customer_advances",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("sales_order_id", sa.Text(), nullable=False, unique=True),
        sa.Column("customer_id", sa.Text(), nullable=False),
        sa.Column("received_on", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="IDR"),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("remaining_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="OPEN"),
        sa.Column(
            "journal_entry_id",
            sa.BigInteger(),
            sa.ForeignKey("journal_entries.id"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_customer_advances_amount"),
        sa.CheckConstraint(
            "remaining_minor >= 0 AND remaining_minor <= amount_minor",
            name="ck_customer_advances_remaining",
        ),
        sa.CheckConstraint("status IN ('OPEN', 'APPLIED')", name="ck_customer_advances_status"),
    )
    op.create_index(
        "idx_customer_advances_customer", "customer_advances", ["customer_id", "status"]
    )


def downgrade() -> None:
    op.drop_index("idx_customer_advances_customer", table_name="customer_advances")
    op.drop_table("customer_advances")
