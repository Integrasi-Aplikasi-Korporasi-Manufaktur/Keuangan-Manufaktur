"""Pemotongan CustomerAdvance pada invoice.

Revision ID: 0011_invoice_advances
Revises: 0010_budget_periods
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0011_invoice_advances"
down_revision = "0010_budget_periods"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "invoices",
        sa.Column(
            "advance_applied_minor",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
    )
    op.create_check_constraint(
        "ck_invoices_advance_applied_non_negative",
        "invoices",
        "advance_applied_minor >= 0",
    )
    op.create_check_constraint(
        "ck_invoices_advance_applied_within_total",
        "invoices",
        "advance_applied_minor <= total_minor",
    )

    conn = op.get_bind()
    rows = conn.execute(
        text(
            "SELECT i.id, i.invoice_no, i.sales_order_id, i.invoice_date, i.total_minor,"
            " i.paid_minor, i.credited_minor, a.id AS advance_id, a.remaining_minor"
            " FROM invoices i JOIN customer_advances a"
            " ON a.sales_order_id = i.sales_order_id"
            " WHERE a.status = 'OPEN' AND a.remaining_minor > 0"
            " AND i.sales_order_id LIKE 'SO-DEMO-%'"
        )
    ).all()
    for row in rows:
        outstanding = row.total_minor - row.paid_minor - row.credited_minor
        applied = min(row.remaining_minor, max(outstanding, 0))
        if applied <= 0:
            continue
        entry_id = conn.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES (:period, :posted_on, :memo) RETURNING id"
            ),
            {
                "period": row.invoice_date.strftime("%Y-%m"),
                "posted_on": row.invoice_date,
                "memo": f"DEMO CustomerAdvance application {row.invoice_no}",
            },
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                " VALUES (:entry_id, 'CustomerAdvance', :amount, 0),"
                " (:entry_id, 'Piutang', 0, :amount)"
            ),
            {"entry_id": entry_id, "amount": applied},
        )
        remaining = row.remaining_minor - applied
        conn.execute(
            text(
                "UPDATE invoices SET advance_applied_minor = :applied, status = :status"
                " WHERE id = :id"
            ),
            {
                "applied": applied,
                "status": "PAID" if outstanding - applied <= 0 else "PARTIALLY_PAID",
                "id": row.id,
            },
        )
        conn.execute(
            text(
                "UPDATE customer_advances SET remaining_minor = :remaining, status = :status"
                " WHERE id = :id"
            ),
            {
                "remaining": remaining,
                "status": "APPLIED" if remaining == 0 else "OPEN",
                "id": row.advance_id,
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        text(
            "UPDATE customer_advances SET remaining_minor = amount_minor, status = 'OPEN'"
            " WHERE sales_order_id LIKE 'SO-DEMO-%' AND status = 'APPLIED'"
        )
    )
    conn.execute(
        text(
            "UPDATE invoices SET status = CASE"
            " WHEN paid_minor + credited_minor >= total_minor THEN 'PAID'"
            " WHEN paid_minor + credited_minor > 0 THEN 'PARTIALLY_PAID'"
            " ELSE 'ISSUED' END"
            " WHERE sales_order_id LIKE 'SO-DEMO-%' AND advance_applied_minor > 0"
        )
    )
    conn.execute(
        text(
            "DELETE FROM journal_lines WHERE entry_id IN"
            " (SELECT id FROM journal_entries WHERE memo LIKE 'DEMO CustomerAdvance application %')"
        )
    )
    conn.execute(
        text(
            "DELETE FROM journal_entries"
            " WHERE memo LIKE 'DEMO CustomerAdvance application %'"
        )
    )
    op.drop_constraint(
        "ck_invoices_advance_applied_within_total", "invoices", type_="check"
    )
    op.drop_constraint(
        "ck_invoices_advance_applied_non_negative", "invoices", type_="check"
    )
    op.drop_column("invoices", "advance_applied_minor")
