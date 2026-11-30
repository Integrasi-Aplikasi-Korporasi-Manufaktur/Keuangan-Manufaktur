"""Pemisahan gross, PPh 21, dan BPJS pada payroll.

Revision ID: 0012_payroll_deductions
Revises: 0011_invoice_advances
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012_payroll_deductions"
down_revision = "0011_invoice_advances"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payroll_accruals",
        sa.Column("gross_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_accruals",
        sa.Column("pph21_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_accruals",
        sa.Column("bpjs_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_accruals",
        sa.Column("paid_pph21_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_accruals",
        sa.Column("paid_bpjs_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.execute("UPDATE payroll_accruals SET gross_minor = total_minor")
    op.create_check_constraint(
        "ck_payroll_accruals_gross", "payroll_accruals", "gross_minor >= total_minor"
    )
    op.create_check_constraint(
        "ck_payroll_accruals_pph21", "payroll_accruals", "pph21_minor >= 0"
    )
    op.create_check_constraint(
        "ck_payroll_accruals_bpjs", "payroll_accruals", "bpjs_minor >= 0"
    )
    op.create_check_constraint(
        "ck_payroll_accruals_paid_pph21",
        "payroll_accruals",
        "paid_pph21_minor >= 0 AND paid_pph21_minor <= pph21_minor",
    )
    op.create_check_constraint(
        "ck_payroll_accruals_paid_bpjs",
        "payroll_accruals",
        "paid_bpjs_minor >= 0 AND paid_bpjs_minor <= bpjs_minor",
    )

    op.add_column(
        "payroll_accrual_lines",
        sa.Column("gross_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_accrual_lines",
        sa.Column("pph21_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_accrual_lines",
        sa.Column("bpjs_minor", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.execute("UPDATE payroll_accrual_lines SET gross_minor = amount_minor")
    op.create_check_constraint(
        "ck_payroll_accrual_lines_gross",
        "payroll_accrual_lines",
        "gross_minor >= amount_minor",
    )

    op.drop_constraint("ck_payments_reference_type", "payments", type_="check")
    op.create_check_constraint(
        "ck_payments_reference_type",
        "payments",
        "reference_type IN ('INVOICE', 'VENDOR_BILL', 'PAYROLL',"
        " 'PAYROLL_PPH21', 'PAYROLL_BPJS')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_payments_reference_type", "payments", type_="check")
    op.create_check_constraint(
        "ck_payments_reference_type",
        "payments",
        "reference_type IN ('INVOICE', 'VENDOR_BILL', 'PAYROLL')",
    )
    op.drop_constraint("ck_payroll_accrual_lines_gross", "payroll_accrual_lines", type_="check")
    op.drop_column("payroll_accrual_lines", "bpjs_minor")
    op.drop_column("payroll_accrual_lines", "pph21_minor")
    op.drop_column("payroll_accrual_lines", "gross_minor")
    op.drop_constraint("ck_payroll_accruals_paid_bpjs", "payroll_accruals", type_="check")
    op.drop_constraint("ck_payroll_accruals_paid_pph21", "payroll_accruals", type_="check")
    op.drop_constraint("ck_payroll_accruals_bpjs", "payroll_accruals", type_="check")
    op.drop_constraint("ck_payroll_accruals_pph21", "payroll_accruals", type_="check")
    op.drop_constraint("ck_payroll_accruals_gross", "payroll_accruals", type_="check")
    op.drop_column("payroll_accruals", "paid_bpjs_minor")
    op.drop_column("payroll_accruals", "paid_pph21_minor")
    op.drop_column("payroll_accruals", "bpjs_minor")
    op.drop_column("payroll_accruals", "pph21_minor")
    op.drop_column("payroll_accruals", "gross_minor")
