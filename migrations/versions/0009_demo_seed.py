"""Seed demo transaksi 2026-11 agar dashboard langsung berisi data.

Revision ID: 0009_demo_seed
Revises: 0008_procurement_payroll
Create Date: 2026-11-30
"""

from __future__ import annotations

from datetime import date, timedelta

from alembic import op
from sqlalchemy import text

revision = "0009_demo_seed"
down_revision = "0008_procurement_payroll"
branch_labels = None
depends_on = None


def _entry(conn, period: str, posted_on: str, memo: str, lines: list[tuple[str, int, int]]) -> int:
    entry_id = conn.execute(
        text(
            "INSERT INTO journal_entries (period, posted_on, memo)"
            " VALUES (:period, :posted_on, :memo) RETURNING id"
        ),
        {"period": period, "posted_on": posted_on, "memo": f"DEMO {memo}"},
    ).scalar_one()
    for account, debit, credit in lines:
        conn.execute(
            text(
                "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                " VALUES (:entry_id, :account, :debit, :credit)"
            ),
            {"entry_id": entry_id, "account": account, "debit": debit, "credit": credit},
        )
    return entry_id


def _invoice(
    conn,
    *,
    sales_order_id: str,
    customer_id: str,
    invoice_date: str,
    term_days: int,
    description: str,
    quantity: int,
    unit_price_minor: int,
    paid_minor: int = 0,
    credited_minor: int = 0,
) -> tuple[int, int]:
    subtotal = quantity * unit_price_minor
    tax = subtotal * 11 // 100
    total = subtotal + tax
    status = "PAID" if paid_minor >= total else "PARTIALLY_PAID" if paid_minor else "ISSUED"
    due_date = (date.fromisoformat(invoice_date) + timedelta(days=term_days)).isoformat()
    invoice_no = f"INV-{sales_order_id}"
    entry_id = _entry(
        conn,
        invoice_date[:7],
        invoice_date,
        f"Invoice {invoice_no} untuk {customer_id}",
        [
            ("Piutang", total, 0),
            ("Pendapatan", 0, subtotal),
            ("PPN Keluar", 0, tax),
        ],
    )
    invoice_id = conn.execute(
        text(
            "INSERT INTO invoices (invoice_no, sales_order_id, customer_id, invoice_date,"
            " due_date, term_days, subtotal_minor, tax_minor, total_minor, paid_minor,"
            " credited_minor, status, journal_entry_id)"
            " VALUES (:invoice_no, :sales_order_id, :customer_id, :invoice_date, :due_date,"
            " :term_days, :subtotal, :tax, :total, :paid, :credited, :status, :entry)"
            " RETURNING id"
        ),
        {
            "invoice_no": invoice_no,
            "sales_order_id": sales_order_id,
            "customer_id": customer_id,
            "invoice_date": invoice_date,
            "due_date": due_date,
            "term_days": term_days,
            "subtotal": subtotal,
            "tax": tax,
            "total": total,
            "paid": paid_minor,
            "credited": credited_minor,
            "status": status,
            "entry": entry_id,
        },
    ).scalar_one()
    conn.execute(
        text(
            "INSERT INTO invoice_items (invoice_id, line_no, description, quantity,"
            " unit_price_minor, amount_minor)"
            " VALUES (:invoice_id, 1, :description, :quantity, :unit_price, :amount)"
        ),
        {
            "invoice_id": invoice_id,
            "description": description,
            "quantity": quantity,
            "unit_price": unit_price_minor,
            "amount": subtotal,
        },
    )
    return invoice_id, total


def _audit(conn, who: str, what: str, after: str, request_id: str) -> None:
    conn.execute(
        text(
            "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
            " VALUES (:who, :what, '{}', :after, :request_id)"
        ),
        {"who": who, "what": what, "after": after, "request_id": request_id},
    )


def upgrade() -> None:
    conn = op.get_bind()
    if conn.execute(
        text("SELECT 1 FROM journal_entries WHERE memo LIKE 'DEMO %' LIMIT 1")
    ).first():
        return

    inv1, _ = _invoice(
        conn,
        sales_order_id="SO-DEMO-2026-11-0001",
        customer_id="CUST-001",
        invoice_date="2026-10-01",
        term_days=30,
        description="Bracket assembly",
        quantity=1000,
        unit_price_minor=10_000,
        paid_minor=5_000_000,
    )

    payment_entry = _entry(
        conn,
        "2026-11",
        "2026-11-05",
        "Payment INV-SO-DEMO-2026-11-0001",
        [("Kas", 5_000_000, 0), ("Piutang", 0, 5_000_000)],
    )
    conn.execute(
        text(
            "INSERT INTO payments (reference_type, reference_id, invoice_id, paid_on,"
            " amount_minor, status, maker, checker, approved_at, journal_entry_id)"
            " VALUES ('INVOICE', :reference_id, :invoice_id, '2026-11-05', 5000000,"
            " 'PAID', 'fin-demo', 'fin-checker', now(), :entry)"
        ),
        {"reference_id": "INV-SO-DEMO-2026-11-0001", "invoice_id": inv1, "entry": payment_entry},
    )

    credit_entry = _entry(
        conn,
        "2026-11",
        "2026-11-08",
        "Credit note CMP-DEMO-001",
        [("Retur Penjualan", 500_000, 0), ("PPN Keluar", 55_000, 0), ("Piutang", 0, 555_000)],
    )
    conn.execute(
        text(
            "INSERT INTO credit_notes (complaint_id, invoice_id, amount_minor, tax_minor,"
            " total_minor, journal_entry_id)"
            " VALUES ('CMP-DEMO-001', :invoice_id, 500000, 55000, 555000, :entry)"
        ),
        {"invoice_id": inv1, "entry": credit_entry},
    )
    conn.execute(
        text("UPDATE invoices SET credited_minor = 555000 WHERE id = :id"), {"id": inv1}
    )

    _invoice(
        conn,
        sales_order_id="SO-DEMO-2026-11-0002",
        customer_id="CUST-002",
        invoice_date="2026-11-05",
        term_days=30,
        description="Filter oli",
        quantity=800,
        unit_price_minor=10_000,
    )
    advance_entry = _entry(
        conn,
        "2026-11",
        "2026-11-06",
        "CustomerAdvance SO-DEMO-2026-11-0002",
        [("Kas", 2_664_000, 0), ("CustomerAdvance", 0, 2_664_000)],
    )
    conn.execute(
        text(
            "INSERT INTO customer_advances (sales_order_id, customer_id, received_on,"
            " amount_minor, remaining_minor, journal_entry_id)"
            " VALUES ('SO-DEMO-2026-11-0002', 'CUST-002', '2026-11-06', 2664000,"
            " 2664000, :entry)"
        ),
        {"entry": advance_entry},
    )

    _invoice(
        conn,
        sales_order_id="SO-DEMO-2026-11-0003",
        customer_id="CUST-003",
        invoice_date="2026-09-20",
        term_days=30,
        description="Filter udara",
        quantity=600,
        unit_price_minor=10_000,
    )
    _invoice(
        conn,
        sales_order_id="SO-DEMO-2026-11-0004",
        customer_id="CUST-004",
        invoice_date="2026-07-01",
        term_days=30,
        description="Filter bahan bakar",
        quantity=400,
        unit_price_minor=10_000,
    )

    bill1_entry = _entry(
        conn,
        "2026-11",
        "2026-11-10",
        "Vendor bill INV-SUP-DEMO-001",
        [("Persediaan", 8_000_000, 0), ("PPN Masukan", 880_000, 0), ("Utang Usaha", 0, 8_880_000)],
    )
    bill1 = conn.execute(
        text(
            "INSERT INTO vendor_bills (bill_no, supplier_invoice_no, po_code, bill_date,"
            " subtotal_minor, tax_minor, payable_minor, journal_entry_id)"
            " VALUES ('INV-SUP-DEMO-001', 'INV-SUP-DEMO-001', 'PO-DEMO-2026-11-001',"
            " '2026-11-10', 8000000, 880000, 8880000, :entry) RETURNING id"
        ),
        {"entry": bill1_entry},
    ).scalar_one()
    conn.execute(
        text(
            "INSERT INTO payments (reference_type, reference_id, vendor_bill_id, paid_on,"
            " amount_minor, status, maker)"
            " VALUES ('VENDOR_BILL', 'INV-SUP-DEMO-001', :bill_id, '2026-11-30', 8880000,"
            " 'PENDING', 'fin-demo')"
        ),
        {"bill_id": bill1},
    )

    bill2_entry = _entry(
        conn,
        "2026-10",
        "2026-10-15",
        "Vendor bill INV-SUP-DEMO-002",
        [("Persediaan", 5_000_000, 0), ("PPN Masukan", 550_000, 0), ("Utang Usaha", 0, 5_550_000)],
    )
    bill2 = conn.execute(
        text(
            "INSERT INTO vendor_bills (bill_no, supplier_invoice_no, po_code, bill_date,"
            " subtotal_minor, tax_minor, payable_minor, paid_minor, status, journal_entry_id)"
            " VALUES ('INV-SUP-DEMO-002', 'INV-SUP-DEMO-002', 'PO-DEMO-2026-11-002',"
            " '2026-10-15', 5000000, 550000, 5550000, 5550000, 'PAID', :entry)"
            " RETURNING id"
        ),
        {"entry": bill2_entry},
    ).scalar_one()
    vendor_payment_entry = _entry(
        conn,
        "2026-10",
        "2026-10-30",
        "Payment INV-SUP-DEMO-002",
        [("Utang Usaha", 5_550_000, 0), ("Kas", 0, 5_550_000)],
    )
    conn.execute(
        text(
            "INSERT INTO payments (reference_type, reference_id, vendor_bill_id, paid_on,"
            " amount_minor, status, maker, checker, approved_at, journal_entry_id)"
            " VALUES ('VENDOR_BILL', 'INV-SUP-DEMO-002', :bill_id, '2026-10-30', 5550000,"
            " 'PAID', 'fin-demo', 'fin-checker', now(), :entry)"
        ),
        {"bill_id": bill2, "entry": vendor_payment_entry},
    )

    payroll_entry = _entry(
        conn,
        "2026-11",
        "2026-11-28",
        "Payroll accrual PAY-DEMO-2026-11",
        [
            ("Beban Gaji", 3_500_000, 0),
            ("Beban Gaji", 2_500_000, 0),
            ("Utang Gaji", 0, 6_000_000),
        ],
    )
    payroll_id = conn.execute(
        text(
            "INSERT INTO payroll_accruals (run_id, period, total_minor, journal_entry_id)"
            " VALUES ('PAY-DEMO-2026-11', '2026-11', 6000000, :entry) RETURNING id"
        ),
        {"entry": payroll_entry},
    ).scalar_one()
    conn.execute(
        text(
            "INSERT INTO payroll_accrual_lines (payroll_id, cost_center, amount_minor)"
            " VALUES (:id, 'WH-01', 3500000), (:id, 'PRD-01', 2500000)"
        ),
        {"id": payroll_id},
    )

    conn.execute(
        text(
            "INSERT INTO budget_reservations (kind, external_ref, cost_center, period,"
            " amount_minor, status, released_at)"
            " VALUES ('SALARY', 'MR-DEMO-2026-11-001', 'WH-01', '2026-11', 6000000,"
            " 'APPROVED', now()),"
            " ('MATERIAL', 'PO-DEMO-2026-11-001', 'PRD-01', '2026-11', 8000000,"
            " 'APPROVED', now()),"
            " ('MATERIAL', 'PO-DEMO-2026-11-003', 'PRD-01', '2026-11', 4000000,"
            " 'APPROVED', NULL)"
        )
    )

    _audit(conn, "crm-kel7", "demo.invoice", '{"invoice_no": "INV-SO-DEMO-2026-11-0001"}', "seed-invoice")
    _audit(conn, "fin-checker", "demo.payment", '{"payment": "INV-SO-DEMO-2026-11-0001"}', "seed-payment")
    _audit(conn, "crm-kel7", "demo.credit-note", '{"complaint_id": "CMP-DEMO-001"}', "seed-credit")
    _audit(conn, "scm-kel8", "demo.vendor-bill", '{"bill_no": "INV-SUP-DEMO-001"}', "seed-bill")
    _audit(conn, "hrm-kel12", "demo.payroll", '{"run_id": "PAY-DEMO-2026-11"}', "seed-payroll")


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("DELETE FROM credit_notes WHERE complaint_id LIKE 'CMP-DEMO-%'"))
    conn.execute(
        text("DELETE FROM customer_advances WHERE sales_order_id LIKE 'SO-DEMO-%'")
    )
    conn.execute(text("DELETE FROM payments WHERE reference_id LIKE '%DEMO%'"))
    conn.execute(
        text(
            "DELETE FROM invoice_items WHERE invoice_id IN"
            " (SELECT id FROM invoices WHERE invoice_no LIKE 'INV-SO-DEMO-%')"
        )
    )
    conn.execute(text("DELETE FROM invoices WHERE invoice_no LIKE 'INV-SO-DEMO-%'"))
    conn.execute(text("DELETE FROM vendor_bills WHERE bill_no LIKE 'INV-SUP-DEMO-%'"))
    conn.execute(
        text(
            "DELETE FROM payroll_accrual_lines WHERE payroll_id IN"
            " (SELECT id FROM payroll_accruals WHERE run_id LIKE 'PAY-DEMO-%')"
        )
    )
    conn.execute(text("DELETE FROM payroll_accruals WHERE run_id LIKE 'PAY-DEMO-%'"))
    conn.execute(
        text("DELETE FROM budget_reservations WHERE external_ref LIKE '%DEMO%'")
    )
    conn.execute(text("DELETE FROM audit_events WHERE what LIKE 'demo.%'"))
    conn.execute(text("DELETE FROM journal_entries WHERE memo LIKE 'DEMO %'"))
