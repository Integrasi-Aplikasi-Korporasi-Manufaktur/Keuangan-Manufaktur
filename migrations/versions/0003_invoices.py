"""Invoice penjualan, baris, dan idempotency key.

Revision ID: 0003_invoices
Revises: 0002_auth
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_invoices"
down_revision = "0002_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "invoices",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("invoice_no", sa.Text(), nullable=False, unique=True),
        sa.Column("sales_order_id", sa.Text(), nullable=False, unique=True),
        sa.Column("customer_id", sa.Text(), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("term_days", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="IDR"),
        sa.Column("subtotal_minor", sa.BigInteger(), nullable=False),
        sa.Column("tax_minor", sa.BigInteger(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("paid_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.Text(), nullable=False, server_default="ISSUED"),
        sa.Column(
            "journal_entry_id",
            sa.BigInteger(),
            sa.ForeignKey("journal_entries.id"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("subtotal_minor >= 0", name="ck_invoices_subtotal_non_negative"),
        sa.CheckConstraint("tax_minor >= 0", name="ck_invoices_tax_non_negative"),
        sa.CheckConstraint("total_minor >= 0", name="ck_invoices_total_non_negative"),
        sa.CheckConstraint("paid_minor >= 0", name="ck_invoices_paid_non_negative"),
        sa.CheckConstraint("due_date >= invoice_date", name="ck_invoices_due_date"),
        sa.CheckConstraint(
            "status IN ('ISSUED', 'PARTIALLY_PAID', 'PAID')", name="ck_invoices_status"
        ),
    )

    op.create_table(
        "invoice_items",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "invoice_id",
            sa.BigInteger(),
            sa.ForeignKey("invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_minor", sa.BigInteger(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("invoice_id", "line_no", name="uq_invoice_items_line"),
        sa.CheckConstraint("quantity > 0", name="ck_invoice_items_quantity"),
        sa.CheckConstraint("unit_price_minor >= 0", name="ck_invoice_items_unit_price"),
        sa.CheckConstraint("amount_minor >= 0", name="ck_invoice_items_amount"),
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("payload_hash", sa.Text(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
    op.drop_table("invoice_items")
    op.drop_table("invoices")
