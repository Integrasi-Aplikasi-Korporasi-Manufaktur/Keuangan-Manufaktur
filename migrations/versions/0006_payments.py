"""Payment maker-checker, callback antrean, dan klien checker.

Revision ID: 0006_payments
Revises: 0005_credit_notes
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_payments"
down_revision = "0005_credit_notes"
branch_labels = None
depends_on = None

CHECKER_HASH = (
    "d59d8074d2fd18d70a9292c2af7168ae:"
    "0847bbf8c484c1c81631787af4189f2e9c5c7d56c0993470ccb819a8a229a39d"
    "8025a43a1f97272614eb2c10b655e74db4e7d870efb835d78335295dce87bc53"
)


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("reference_type", sa.Text(), nullable=False),
        sa.Column("reference_id", sa.Text(), nullable=False),
        sa.Column(
            "invoice_id",
            sa.BigInteger(),
            sa.ForeignKey("invoices.id"),
            nullable=True,
        ),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="IDR"),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="PENDING"),
        sa.Column("maker", sa.Text(), nullable=False),
        sa.Column("checker", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "journal_entry_id",
            sa.BigInteger(),
            sa.ForeignKey("journal_entries.id"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_payments_amount"),
        sa.CheckConstraint(
            "status IN ('PENDING', 'PAID', 'FAILED')", name="ck_payments_status"
        ),
        sa.CheckConstraint(
            "reference_type IN ('INVOICE', 'VENDOR_BILL', 'PAYROLL')",
            name="ck_payments_reference_type",
        ),
    )
    op.create_index("idx_payments_reference", "payments", ["reference_type", "reference_id"])

    op.create_table(
        "callback_attempts",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "payment_id",
            sa.BigInteger(),
            sa.ForeignKey("payments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("request_id", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('PENDING', 'SENT')", name="ck_callback_attempts_status"),
    )
    op.create_index(
        "idx_callback_attempts_pending", "callback_attempts", ["status"]
    )

    op.execute(
        sa.text(
            "INSERT INTO api_clients (client_id, secret_hash, scopes)"
            " VALUES ('fin-checker', :hash, 'dashboard:read,internal:write')"
        ).bindparams(hash=CHECKER_HASH)
    )


def downgrade() -> None:
    op.execute("DELETE FROM api_clients WHERE client_id = 'fin-checker'")
    op.drop_index("idx_callback_attempts_pending", table_name="callback_attempts")
    op.drop_table("callback_attempts")
    op.drop_index("idx_payments_reference", table_name="payments")
    op.drop_table("payments")
