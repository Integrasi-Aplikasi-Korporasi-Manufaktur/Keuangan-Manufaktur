"""CreditNote dan kolom credited_minor pada invoice.

Revision ID: 0005_credit_notes
Revises: 0004_customer_advances
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_credit_notes"
down_revision = "0004_customer_advances"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "invoices",
        sa.Column("credited_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "ck_invoices_credited_non_negative", "invoices", "credited_minor >= 0"
    )
    op.create_table(
        "credit_notes",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("complaint_id", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "invoice_id",
            sa.BigInteger(),
            sa.ForeignKey("invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("tax_minor", sa.BigInteger(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="IDR"),
        sa.Column(
            "journal_entry_id",
            sa.BigInteger(),
            sa.ForeignKey("journal_entries.id"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_credit_notes_amount"),
        sa.CheckConstraint("tax_minor >= 0", name="ck_credit_notes_tax"),
        sa.CheckConstraint("total_minor > 0", name="ck_credit_notes_total"),
    )
    op.create_index("idx_credit_notes_invoice", "credit_notes", ["invoice_id"])


def downgrade() -> None:
    op.drop_index("idx_credit_notes_invoice", table_name="credit_notes")
    op.drop_table("credit_notes")
    op.drop_constraint("ck_invoices_credited_non_negative", "invoices", type_="check")
    op.drop_column("invoices", "credited_minor")
