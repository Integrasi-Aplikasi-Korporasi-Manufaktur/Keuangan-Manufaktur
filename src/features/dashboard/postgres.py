"""Read model dashboard dari PostgreSQL. Laporan dihitung ulang dari jurnal."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date

from sqlalchemy import text

from features.budget import repository as budget_repository
from features.order_to_cash.service import aging_bucket
from shared import journal
from shared.db import engine


def snapshot(*, period: str | None, as_of: str) -> dict[str, object]:
    day = date.fromisoformat(as_of)
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT id, period, posted_on, memo FROM journal_entries ORDER BY id DESC")
        ).all()
        line_rows = connection.execute(
            text("SELECT entry_id, account, debit_minor, credit_minor FROM journal_lines ORDER BY id")
        ).all()
        events = connection.execute(
            text(
                "SELECT who, what, before_json, after_json, request_id FROM audit_events"
                " ORDER BY id DESC"
            )
        ).all()
        receivable_rows = connection.execute(
            text(
                "SELECT customer_id, due_date, total_minor - paid_minor - credited_minor"
                " - advance_applied_minor AS outstanding FROM invoices"
                " WHERE total_minor - paid_minor - credited_minor"
                " - advance_applied_minor > 0"
                " ORDER BY customer_id, due_date"
            )
        ).all()
        bill_rows = connection.execute(
            text(
                "SELECT bill_no, po_code, bill_date, payable_minor, paid_minor, status"
                " FROM vendor_bills WHERE payable_minor - paid_minor > 0"
                " ORDER BY bill_date, id"
            )
        ).all()
        payment_rows = connection.execute(
            text(
                "SELECT id, reference_type, reference_id, paid_on, amount_minor, maker, first_checker"
                " FROM payments WHERE status = 'PENDING' ORDER BY id"
            )
        ).all()
        payroll_rows = connection.execute(
            text(
                "SELECT run_id, period, total_minor, paid_minor, status, gross_minor,"
                " pph21_minor, bpjs_minor, paid_pph21_minor, paid_bpjs_minor"
                " FROM payroll_accruals"
                + (" WHERE period = :period" if period is not None else "")
                + " ORDER BY period DESC, id"
            ),
            {"period": period} if period is not None else {},
        ).all()
        advance_rows = connection.execute(
            text(
                "SELECT sales_order_id, customer_id, received_on, amount_minor,"
                " remaining_minor, status FROM customer_advances"
                " WHERE remaining_minor > 0 ORDER BY received_on, id"
            )
        ).all()
        credit_note_rows = connection.execute(
            text(
                "SELECT complaint_id, total_minor, created_at FROM credit_notes"
                " ORDER BY created_at DESC, id DESC"
            )
        ).all()
        debit_note_rows = connection.execute(
            text(
                "SELECT debit_note_no, complaint_id, supplier_code, amount_minor, issued_on"
                " FROM vendor_debit_notes ORDER BY issued_on DESC, debit_note_no DESC"
            )
        ).all()
        production_rows = connection.execute(
            text(
                "SELECT order_code, amount_minor, recorded_on FROM production_costs"
                " ORDER BY recorded_on DESC, order_code DESC"
            )
        ).all()
        consumption_rows = connection.execute(
            text(
                "SELECT consumption_id, po_code, amount_minor, payable_minor, consumption_date"
                " FROM material_consumptions ORDER BY consumption_date DESC, consumption_id DESC"
            )
        ).all()
        period_status = connection.execute(
            text("SELECT status FROM period_closes WHERE period = :period"),
            {"period": period or as_of[:7]},
        ).scalar()

    lines: dict[int, list[dict[str, object]]] = defaultdict(list)
    for entry_id, account, debit, credit in line_rows:
        lines[entry_id].append({"account": account, "debit": debit, "credit": credit})
    entries = [
        {
            "period": row.period,
            "date": row.posted_on.isoformat(),
            "memo": row.memo,
            "lines": lines[row.id],
        }
        for row in rows
    ]
    balance_sheet = journal.balance_sheet(entries, as_of)

    buckets = {bucket: 0 for bucket in journal.BUCKETS}
    customers: dict[str, dict[str, object]] = {}
    for row in receivable_rows:
        customer = customers.setdefault(
            row.customer_id,
            {
                "customer_id": row.customer_id,
                "buckets_minor": {bucket: 0 for bucket in journal.BUCKETS},
                "overdue_minor": 0,
                "outstanding_minor": 0,
            },
        )
        bucket = aging_bucket(row.due_date, day)
        customer["buckets_minor"][bucket] += row.outstanding
        customer["outstanding_minor"] += row.outstanding
        buckets[bucket] += row.outstanding
        if row.due_date < day:
            customer["overdue_minor"] += row.outstanding

    bills = [
        {
            "bill_no": row.bill_no,
            "po_code": row.po_code,
            "bill_date": row.bill_date.isoformat(),
            "age_days": (day - row.bill_date).days,
            "payable_minor": row.payable_minor,
            "paid_minor": row.paid_minor,
            "outstanding_minor": row.payable_minor - row.paid_minor,
            "status": row.status,
        }
        for row in bill_rows
    ]
    pending = [
        {
            "payment_id": row.id,
            "reference_type": row.reference_type,
            "reference_id": row.reference_id,
            "paid_on": row.paid_on.isoformat(),
            "amount_minor": row.amount_minor,
            "maker": row.maker,
            "first_checker": row.first_checker,
        }
        for row in payment_rows
    ]
    payroll = [
        {
            "run_id": row.run_id,
            "period": row.period,
            "total_minor": row.total_minor,
            "paid_minor": row.paid_minor,
            "status": row.status,
            "payment_status": "PAID" if row.paid_minor >= row.total_minor else "UNPAID",
            "gross_minor": row.gross_minor,
            "pph21_minor": row.pph21_minor,
            "bpjs_minor": row.bpjs_minor,
            "paid_pph21_minor": row.paid_pph21_minor,
            "paid_bpjs_minor": row.paid_bpjs_minor,
        }
        for row in payroll_rows
    ]
    advances = [
        {
            "sales_order_id": row.sales_order_id,
            "customer_id": row.customer_id,
            "received_on": row.received_on.isoformat(),
            "amount_minor": row.amount_minor,
            "remaining_minor": row.remaining_minor,
            "status": row.status,
        }
        for row in advance_rows
    ]
    credit_notes = [
        {
            "complaint_id": row.complaint_id,
            "total_minor": row.total_minor,
            "created_at": row.created_at.isoformat(),
        }
        for row in credit_note_rows
    ]
    vendor_debit_notes = [
        {
            "debit_note_no": row.debit_note_no,
            "complaint_id": row.complaint_id,
            "supplier_code": row.supplier_code,
            "amount_minor": row.amount_minor,
            "issued_on": row.issued_on.isoformat(),
        }
        for row in debit_note_rows
    ]
    production_orders = [
        {
            "order_code": row.order_code,
            "amount_minor": row.amount_minor,
            "recorded_on": row.recorded_on.isoformat(),
        }
        for row in production_rows
    ]
    consumptions = [
        {
            "consumption_id": row.consumption_id,
            "po_code": row.po_code,
            "amount_minor": row.amount_minor,
            "payable_minor": row.payable_minor,
            "consumption_date": row.consumption_date.isoformat(),
        }
        for row in consumption_rows
    ]
    budget_detail = budget_repository.detail(period)
    budgets = budget_repository.report()
    receivables_minor = sum(buckets.values())
    payables_minor = sum(int(bill["outstanding_minor"]) for bill in bills)
    pending_minor = sum(int(payment["amount_minor"]) for payment in pending)

    return {
        "period": period or as_of[:7],
        "as_of": as_of,
        "summary": {
            "cash_minor": balance_sheet["assets"]["Kas"],
            "receivables_minor": receivables_minor,
            "payables_minor": payables_minor,
            "pending_payments_count": len(pending),
            "pending_payments_minor": pending_minor,
            "budget_remaining_minor": sum(budgets.values()),
            "period_status": "CLOSED" if period_status == "CLOSED" else "OPEN",
        },
        "receivables": {
            "as_of": as_of,
            "buckets_minor": buckets,
            "customers": list(customers.values()),
        },
        "payables": {"outstanding_minor": payables_minor, "bills": bills},
        "payments": {
            "pending": pending,
            "pending_count": len(pending),
            "pending_minor": pending_minor,
        },
        "budgets": budgets,
        "budget_periods": budget_detail["periods"],
        "budget_reservations": budget_detail["reservations"],
        "advances": {
            "outstanding_minor": sum(int(item["remaining_minor"]) for item in advances),
            "items": advances,
        },
        "credit_notes": {
            "total_minor": sum(int(item["total_minor"]) for item in credit_notes),
            "items": credit_notes,
        },
        "vendor_debit_notes": {
            "total_minor": sum(int(item["amount_minor"]) for item in vendor_debit_notes),
            "items": vendor_debit_notes,
        },
        "production": {
            "costs_minor": sum(int(item["amount_minor"]) for item in production_orders),
            "orders": production_orders,
            "consumption_minor": sum(int(item["amount_minor"]) for item in consumptions),
            "consumptions": consumptions,
        },
        "payroll": {
            "accruals": payroll,
            "outstanding_minor": sum(
                int(item["total_minor"]) - int(item["paid_minor"]) for item in payroll
            ),
        },
        "journal": [item for item in entries if period is None or item["period"] == period],
        "audit": [
            {
                "who": event.who,
                "what": event.what,
                "before": json.loads(event.before_json),
                "after": json.loads(event.after_json),
                "request_id": event.request_id,
            }
            for event in events
        ],
        "profit_loss": journal.profit_loss(entries, period or as_of[:7]),
        "balance_sheet": balance_sheet,
    }
