"""Anggaran, PO/GR, vendor bill, konsumsi, debit note, dan payroll.

Revision ID: 0008_procurement_payroll
Revises: 0007_periods
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008_procurement_payroll"
down_revision = "0007_periods"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "budgets",
        sa.Column("cost_center", sa.Text(), primary_key=True),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    budgets = sa.table(
        "budgets", sa.column("cost_center", sa.Text()), sa.column("total_minor", sa.BigInteger())
    )
    op.bulk_insert(
        budgets,
        [
            {"cost_center": "WH-01", "total_minor": 300_000_000},
            {"cost_center": "PRD-01", "total_minor": 200_000_000},
        ],
    )

    op.create_table(
        "budget_reservations",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("external_ref", sa.Text(), nullable=False),
        sa.Column(
            "cost_center", sa.Text(), sa.ForeignKey("budgets.cost_center"), nullable=False
        ),
        sa.Column("period", sa.String(length=7), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("kind", "external_ref", name="uq_budget_reservations_ref"),
        sa.CheckConstraint("kind IN ('SALARY', 'MATERIAL')", name="ck_budget_reservations_kind"),
        sa.CheckConstraint("amount_minor > 0", name="ck_budget_reservations_amount"),
        sa.CheckConstraint("period LIKE '____-__'", name="ck_budget_reservations_period"),
        sa.CheckConstraint(
            "status IN ('APPROVED', 'PENDING_APPROVAL')", name="ck_budget_reservations_status"
        ),
    )
    op.create_index(
        "idx_budget_reservations_active", "budget_reservations", ["cost_center", "released_at"]
    )

    op.create_table(
        "vendor_bills",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("bill_no", sa.Text(), nullable=False, unique=True),
        sa.Column("supplier_invoice_no", sa.Text(), nullable=False, unique=True),
        sa.Column("po_code", sa.Text(), nullable=False, unique=True),
        sa.Column("bill_date", sa.Date(), nullable=False),
        sa.Column("subtotal_minor", sa.BigInteger(), nullable=False),
        sa.Column("tax_minor", sa.BigInteger(), nullable=False),
        sa.Column("payable_minor", sa.BigInteger(), nullable=False),
        sa.Column("paid_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.Text(), nullable=False, server_default="MATCHED"),
        sa.Column(
            "journal_entry_id",
            sa.BigInteger(),
            sa.ForeignKey("journal_entries.id"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("payable_minor > 0", name="ck_vendor_bills_payable"),
        sa.CheckConstraint("status IN ('MATCHED', 'PAID')", name="ck_vendor_bills_status"),
    )

    op.create_table(
        "material_consumptions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("consumption_id", sa.Text(), nullable=False, unique=True),
        sa.Column("po_code", sa.Text(), nullable=False),
        sa.Column("gr_code", sa.Text(), nullable=False),
        sa.Column("item_code", sa.Text(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("unit_price_minor", sa.BigInteger(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("tax_minor", sa.BigInteger(), nullable=False),
        sa.Column("payable_minor", sa.BigInteger(), nullable=False),
        sa.Column("consumption_date", sa.Date(), nullable=False),
        sa.Column(
            "journal_entry_id",
            sa.BigInteger(),
            sa.ForeignKey("journal_entries.id"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("qty > 0", name="ck_material_consumptions_qty"),
    )

    op.create_table(
        "production_costs",
        sa.Column("order_code", sa.Text(), primary_key=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("recorded_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_production_costs_amount"),
    )

    op.create_table(
        "vendor_debit_notes",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("debit_note_no", sa.Text(), nullable=False, unique=True),
        sa.Column("complaint_id", sa.Text(), nullable=False, unique=True),
        sa.Column("supplier_code", sa.Text(), nullable=False),
        sa.Column("lot_no", sa.Text(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="IDR"),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_vendor_debit_notes_amount"),
    )

    op.create_table(
        "payroll_accruals",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("run_id", sa.Text(), nullable=False, unique=True),
        sa.Column("period", sa.String(length=7), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("paid_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.Text(), nullable=False, server_default="POSTED"),
        sa.Column(
            "journal_entry_id",
            sa.BigInteger(),
            sa.ForeignKey("journal_entries.id"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("total_minor > 0", name="ck_payroll_accruals_total"),
        sa.CheckConstraint("status IN ('POSTED', 'PAID')", name="ck_payroll_accruals_status"),
    )
    op.create_table(
        "payroll_accrual_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "payroll_id",
            sa.BigInteger(),
            sa.ForeignKey("payroll_accruals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("cost_center", sa.Text(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_payroll_accrual_lines_amount"),
    )

    op.add_column("payments", sa.Column("vendor_bill_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        "fk_payments_vendor_bill", "payments", "vendor_bills", ["vendor_bill_id"], ["id"]
    )
    op.add_column("payments", sa.Column("payroll_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        "fk_payments_payroll", "payments", "payroll_accruals", ["payroll_id"], ["id"]
    )

    op.alter_column("callback_attempts", "payment_id", nullable=True)
    op.add_column(
        "callback_attempts",
        sa.Column("target", sa.Text(), nullable=False, server_default="CRM"),
    )


def downgrade() -> None:
    op.drop_column("callback_attempts", "target")
    op.alter_column("callback_attempts", "payment_id", nullable=False)
    op.drop_constraint("fk_payments_payroll", "payments", type_="foreignkey")
    op.drop_column("payments", "payroll_id")
    op.drop_constraint("fk_payments_vendor_bill", "payments", type_="foreignkey")
    op.drop_column("payments", "vendor_bill_id")
    op.drop_table("payroll_accrual_lines")
    op.drop_table("payroll_accruals")
    op.drop_table("vendor_debit_notes")
    op.drop_table("production_costs")
    op.drop_table("material_consumptions")
    op.drop_table("vendor_bills")
    op.drop_index("idx_budget_reservations_active", table_name="budget_reservations")
    op.drop_table("budget_reservations")
    op.drop_table("budgets")
