"""Penyimpanan invoice: invoice, baris, jurnal, audit, dan idempotency key."""

from __future__ import annotations

import json
from datetime import date

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from features.order_to_cash import callbacks
from features.order_to_cash.service import aging_bucket, payment_status, ppn_minor
from shared import events, idempotency
from shared.db import engine
from shared.periods import ensure_open
from shared.errors import ApiError

# Pembayaran di atas ambang ini butuh dua checker berbeda (approval_level 1 lalu 2).
SECOND_APPROVER_THRESHOLD_MINOR = 100_000_000  # Rp100.000.000; amount_minor dalam rupiah utuh


def _enqueue_invoice_callback(
    connection,
    *,
    invoice_no: str,
    sales_order_id: str,
    status: str,
    paid_minor: int,
    outstanding_minor: int,
    request_id: str,
    payment_id: int | None = None,
) -> int:
    return callbacks.enqueue(
        connection,
        target="CRM",
        url=(
            f"{callbacks.crm_base_url()}/api/v1/external/invoices/"
            f"{invoice_no}/payment-callback"
        ),
        payload={
            "invoice_no": invoice_no,
            "sales_order_id": sales_order_id,
            "status": status,
            "paid_minor": paid_minor,
            "outstanding_minor": outstanding_minor,
            "currency": "IDR",
        },
        key=(
            f"invoice:{sales_order_id}:created"
            if payment_id is None
            else f"invoice:{sales_order_id}:payment:{payment_id}"
        ),
        request_id=request_id,
        payment_id=payment_id,
    )


def _enqueue_sales_order_completion(
    connection,
    *,
    sales_order_id: str,
    request_id: str,
    payment_id: int | None = None,
) -> int:
    return callbacks.enqueue(
        connection,
        target="CRM",
        url=f"{callbacks.crm_base_url()}/sales-orders/{sales_order_id}/status",
        method="PATCH",
        payload={"status": "COMPLETED"},
        key=f"sales-order-status:{sales_order_id}:COMPLETED",
        request_id=request_id,
        payment_id=payment_id,
    )


def _insert(payload: dict, key: str, payload_hash: str, client_id: str, request_id: str) -> tuple[int, dict]:
    invoice_no = f"INV-{payload['sales_order_id']}"
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        ensure_open(connection, payload["invoice_date"][:7])

        advance = connection.execute(
            text(
                "SELECT id, customer_id, remaining_minor FROM customer_advances"
                " WHERE sales_order_id = :sales_order_id AND status = 'OPEN' FOR UPDATE"
            ),
            {"sales_order_id": payload["sales_order_id"]},
        ).first()
        if advance is not None and advance.customer_id != payload["customer_id"]:
            raise ApiError(
                422,
                "ADVANCE_CUSTOMER_MISMATCH",
                f"CustomerAdvance {payload['sales_order_id']} milik customer lain",
            )
        applied = (
            min(int(advance.remaining_minor), payload["total_minor"])
            if advance is not None
            else 0
        )
        receivable = payload["total_minor"] - applied
        status = "PAID" if receivable == 0 else "PARTIALLY_PAID" if applied else "ISSUED"

        journal_entry_id = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES (:period, :posted_on, :memo) RETURNING id"
            ),
            {
                "period": payload["invoice_date"][:7],
                "posted_on": payload["invoice_date"],
                "memo": f"Invoice {invoice_no} untuk {payload['customer_id']}",
            },
        ).scalar_one()
        lines = [
            {
                "entry_id": journal_entry_id,
                "account": "Piutang",
                "debit": receivable,
                "credit": 0,
            },
            {
                "entry_id": journal_entry_id,
                "account": "Pendapatan",
                "debit": 0,
                "credit": payload["subtotal_minor"],
            },
            {
                "entry_id": journal_entry_id,
                "account": "PPN Keluar",
                "debit": 0,
                "credit": payload["tax_minor"],
            },
        ]
        if applied:
            lines.append(
                {
                    "entry_id": journal_entry_id,
                    "account": "CustomerAdvance",
                    "debit": applied,
                    "credit": 0,
                }
            )
        connection.execute(
            text(
                "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                " VALUES (:entry_id, :account, :debit, :credit)"
            ),
            lines,
        )

        invoice_id = connection.execute(
            text(
                "INSERT INTO invoices (invoice_no, sales_order_id, customer_id, invoice_date,"
                " due_date, term_days, subtotal_minor, tax_minor, total_minor,"
                " advance_applied_minor, status, journal_entry_id)"
                " VALUES (:invoice_no, :sales_order_id, :customer_id, :invoice_date, :due_date,"
                " :term_days, :subtotal_minor, :tax_minor, :total_minor,"
                " :advance_applied_minor, :status, :journal_entry_id)"
                " RETURNING id"
            ),
            {
                "invoice_no": invoice_no,
                "sales_order_id": payload["sales_order_id"],
                "customer_id": payload["customer_id"],
                "invoice_date": payload["invoice_date"],
                "due_date": payload["due_date"],
                "term_days": payload["term_days"],
                "subtotal_minor": payload["subtotal_minor"],
                "tax_minor": payload["tax_minor"],
                "total_minor": payload["total_minor"],
                "advance_applied_minor": applied,
                "status": status,
                "journal_entry_id": journal_entry_id,
            },
        ).scalar_one()
        if advance is not None and applied:
            remaining = int(advance.remaining_minor) - applied
            connection.execute(
                text(
                    "UPDATE customer_advances SET remaining_minor = :remaining,"
                    " status = :status WHERE id = :id"
                ),
                {
                    "remaining": remaining,
                    "status": "APPLIED" if remaining == 0 else "OPEN",
                    "id": advance.id,
                },
            )
            _enqueue_invoice_callback(
                connection,
                invoice_no=invoice_no,
                sales_order_id=payload["sales_order_id"],
                status=payment_status(status),
                paid_minor=applied,
                outstanding_minor=receivable,
                request_id=request_id,
            )
            if status == "PAID":
                _enqueue_sales_order_completion(
                    connection,
                    sales_order_id=payload["sales_order_id"],
                    request_id=request_id,
                )

        for line_no, item in enumerate(payload["items"], start=1):
            connection.execute(
                text(
                    "INSERT INTO invoice_items (invoice_id, line_no, description, quantity,"
                    " unit_price_minor, amount_minor)"
                    " VALUES (:invoice_id, :line_no, :description, :quantity,"
                    " :unit_price_minor, :amount_minor)"
                ),
                {"invoice_id": invoice_id, "line_no": line_no, **item},
            )

        response = {
            "invoice_id": invoice_id,
            "invoice_no": invoice_no,
            "sales_order_id": payload["sales_order_id"],
            "customer_id": payload["customer_id"],
            "status": status,
            "invoice_date": payload["invoice_date"],
            "due_date": payload["due_date"],
            "currency": "IDR",
            "subtotal_minor": payload["subtotal_minor"],
            "tax_minor": payload["tax_minor"],
            "total_minor": payload["total_minor"],
            "advance_applied_minor": applied,
            "receivable_minor": receivable,
            "journal_entry_id": journal_entry_id,
            "items": payload["items"],
        }
        response_json = json.dumps(response, sort_keys=True)
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, '{}', :after_json, :request_id)"
            ),
            {
                "who": client_id,
                "what": f"invoice.post {invoice_no}",
                "after_json": response_json,
                "request_id": request_id,
            },
        )
        idempotency.write(connection, key, payload_hash, 201, response)
        return 201, response


def post_invoice(
    *, payload: dict, key: str, payload_hash: str, client_id: str, request_id: str
) -> tuple[int, dict]:
    try:
        return _insert(payload, key, payload_hash, client_id, request_id)
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(
            409,
            "INVOICE_EXISTS",
            f"Sales order {payload['sales_order_id']} sudah punya invoice",
        ) from None


def credit_totals(customer_id: str) -> tuple[int, int]:
    """Piutang belum lunas dan advance yang belum terpakai untuk satu customer."""
    with engine.connect() as connection:
        unpaid = connection.execute(
            text(
                "SELECT COALESCE(SUM(total_minor - paid_minor - credited_minor"
                " - advance_applied_minor), 0) FROM invoices"
                " WHERE customer_id = :customer_id AND status <> 'PAID'"
            ),
            {"customer_id": customer_id},
        ).scalar_one()
        advance = connection.execute(
            text(
                "SELECT COALESCE(SUM(remaining_minor), 0) FROM customer_advances"
                " WHERE customer_id = :customer_id AND status = 'OPEN'"
            ),
            {"customer_id": customer_id},
        ).scalar_one()
    return int(unpaid), int(advance)


def _insert_advance(
    payload: dict, key: str, payload_hash: str, client_id: str, request_id: str
) -> tuple[int, dict]:
    sales_order_id = payload["sales_order_id"]
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        ensure_open(connection, payload["received_on"][:7])

        previous = connection.execute(
            text("SELECT status FROM customer_advances WHERE sales_order_id = :id"),
            {"id": sales_order_id},
        ).first()
        if previous is not None and previous.status == "REFUNDED":
            raise ApiError(
                409,
                "ADVANCE_ALREADY_REFUNDED",
                f"CustomerAdvance {sales_order_id} sudah direfund; pembatalan bersifat final",
            )

        journal_entry_id = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES (:period, :posted_on, :memo) RETURNING id"
            ),
            {
                "period": payload["received_on"][:7],
                "posted_on": payload["received_on"],
                "memo": f"CustomerAdvance {sales_order_id} dari {payload['customer_id']}",
            },
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                " VALUES (:entry_id, 'Kas', :amount, 0),"
                " (:entry_id, 'CustomerAdvance', 0, :amount)"
            ),
            {"entry_id": journal_entry_id, "amount": payload["amount_minor"]},
        )
        advance_id = connection.execute(
            text(
                "INSERT INTO customer_advances (sales_order_id, customer_id, received_on,"
                " amount_minor, remaining_minor, journal_entry_id)"
                " VALUES (:sales_order_id, :customer_id, :received_on, :amount_minor,"
                " :amount_minor, :journal_entry_id) RETURNING id"
            ),
            {
                "sales_order_id": sales_order_id,
                "customer_id": payload["customer_id"],
                "received_on": payload["received_on"],
                "amount_minor": payload["amount_minor"],
                "journal_entry_id": journal_entry_id,
            },
        ).scalar_one()

        invoice = connection.execute(
            text(
                "SELECT id, customer_id, invoice_no, total_minor, paid_minor, credited_minor,"
                " advance_applied_minor, status FROM invoices"
                " WHERE sales_order_id = :sales_order_id FOR UPDATE"
            ),
            {"sales_order_id": sales_order_id},
        ).first()
        applied = 0
        application_entry_id: int | None = None
        if invoice is not None and invoice.status != "PAID":
            if invoice.customer_id != payload["customer_id"]:
                raise ApiError(
                    422,
                    "ADVANCE_CUSTOMER_MISMATCH",
                    f"CustomerAdvance {sales_order_id} adalah invoice customer lain",
                )
            outstanding = (
                invoice.total_minor
                - invoice.paid_minor
                - invoice.credited_minor
                - invoice.advance_applied_minor
            )
            applied = min(payload["amount_minor"], max(outstanding, 0))
        if applied:
            application_entry_id = connection.execute(
                text(
                    "INSERT INTO journal_entries (period, posted_on, memo)"
                    " VALUES (:period, :posted_on, :memo) RETURNING id"
                ),
                {
                    "period": payload["received_on"][:7],
                    "posted_on": payload["received_on"],
                    "memo": f"CustomerAdvance {sales_order_id} ke {invoice.invoice_no}",
                },
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, 'CustomerAdvance', :amount, 0),"
                    " (:entry_id, 'Piutang', 0, :amount)"
                ),
                {"entry_id": application_entry_id, "amount": applied},
            )
            remaining_after = outstanding - applied
            connection.execute(
                text(
                    "UPDATE invoices SET advance_applied_minor = advance_applied_minor + :amount,"
                    " status = :status WHERE id = :id"
                ),
                {
                    "amount": applied,
                    "status": "PAID" if remaining_after == 0 else "PARTIALLY_PAID",
                    "id": invoice.id,
                },
            )
            _enqueue_invoice_callback(
                connection,
                invoice_no=invoice.invoice_no,
                sales_order_id=sales_order_id,
                status=payment_status("PAID" if remaining_after == 0 else "PARTIALLY_PAID"),
                paid_minor=applied,
                outstanding_minor=remaining_after,
                request_id=request_id,
            )
            if remaining_after == 0:
                _enqueue_sales_order_completion(
                    connection,
                    sales_order_id=sales_order_id,
                    request_id=request_id,
                )

        remaining = payload["amount_minor"] - applied
        if applied:
            connection.execute(
                text(
                    "UPDATE customer_advances SET remaining_minor = :remaining,"
                    " status = :status WHERE id = :id"
                ),
                {
                    "remaining": remaining,
                    "status": "APPLIED" if remaining == 0 else "OPEN",
                    "id": advance_id,
                },
            )

        response = {
            "advance_id": advance_id,
            "sales_order_id": sales_order_id,
            "customer_id": payload["customer_id"],
            "status": "APPLIED" if remaining == 0 else "OPEN",
            "received_on": payload["received_on"],
            "currency": "IDR",
            "amount_minor": payload["amount_minor"],
            "remaining_minor": remaining,
            "journal_entry_id": journal_entry_id,
        }
        if applied:
            response["advance_applied_minor"] = applied
            response["applied_invoice_no"] = invoice.invoice_no
            response["application_journal_entry_id"] = application_entry_id
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, '{}', :after_json, :request_id)"
            ),
            {
                "who": client_id,
                "what": f"customer-advance.post {sales_order_id}",
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request_id,
            },
        )
        idempotency.write(connection, key, payload_hash, 201, response)
        return 201, response


def _advance_shape(value: dict) -> str:
    return f"{value.get('customer_id', '?')}/{value.get('amount_minor', '?')}/{value.get('received_on', '?')}"


def _enrich_advance_conflict(exc: ApiError, key: str, payload: dict) -> ApiError:
    """Sebutkan nilai tersimpan vs yang diterima agar 409 bisa didiagnosis dari respons."""
    if exc.code != "IDEMPOTENCY_CONFLICT":
        return exc
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT response_json FROM idempotency_keys WHERE key = :key"),
            {"key": key},
        ).first()
    stored = json.loads(row.response_json) if row is not None else {}
    return ApiError(
        409,
        exc.code,
        f"payload berbeda untuk {key}: tersimpan {_advance_shape(stored)},"
        f" diterima {_advance_shape(payload)}",
    )


def post_customer_advance(
    *, payload: dict, key: str, payload_hash: str, client_id: str, request_id: str
) -> tuple[int, dict]:
    try:
        return _insert_advance(payload, key, payload_hash, client_id, request_id)
    except ApiError as exc:
        raise _enrich_advance_conflict(exc, key, payload) from None
    except IntegrityError:
        try:
            with engine.connect() as connection:
                stored = idempotency.read(connection, key, payload_hash)
        except ApiError as exc:
            raise _enrich_advance_conflict(exc, key, payload) from None
        if stored is not None:
            return stored
        raise ApiError(
            409,
            "ADVANCE_EXISTS",
            f"Sales order {payload['sales_order_id']} sudah punya CustomerAdvance",
        ) from None


def _insert_advance_refund(
    payload: dict, key: str, payload_hash: str, client_id: str, request_id: str
) -> tuple[int, dict]:
    sales_order_id = payload["sales_order_id"]
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        ensure_open(connection, payload["refunded_on"][:7])

        advance = connection.execute(
            text(
                "SELECT id, customer_id, amount_minor, remaining_minor, status"
                " FROM customer_advances WHERE sales_order_id = :id FOR UPDATE"
            ),
            {"id": sales_order_id},
        ).first()
        if advance is None:
            raise ApiError(404, "ADVANCE_NOT_FOUND", f"CustomerAdvance {sales_order_id} tidak ada")
        if advance.status == "REFUNDED":
            raise ApiError(
                409, "ADVANCE_ALREADY_REFUNDED", f"CustomerAdvance {sales_order_id} sudah direfund"
            )
        if advance.status != "OPEN" or advance.remaining_minor != advance.amount_minor:
            raise ApiError(
                422,
                "ADVANCE_ALREADY_APPLIED",
                f"CustomerAdvance {sales_order_id} sudah dipakai invoice dan tidak bisa direfund",
            )

        journal_entry_id = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES (:period, :posted_on, :memo) RETURNING id"
            ),
            {
                "period": payload["refunded_on"][:7],
                "posted_on": payload["refunded_on"],
                "memo": f"Refund CustomerAdvance {sales_order_id}",
            },
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                " VALUES (:entry_id, 'CustomerAdvance', :amount, 0),"
                " (:entry_id, 'Kas', 0, :amount)"
            ),
            {"entry_id": journal_entry_id, "amount": advance.amount_minor},
        )
        connection.execute(
            text(
                "UPDATE customer_advances SET remaining_minor = 0, status = 'REFUNDED',"
                " refunded_on = :refunded_on WHERE id = :id"
            ),
            {"refunded_on": payload["refunded_on"], "id": advance.id},
        )

        response = {
            "advance_id": advance.id,
            "sales_order_id": sales_order_id,
            "status": "REFUNDED",
            "refunded_on": payload["refunded_on"],
            "currency": "IDR",
            "amount_minor": advance.amount_minor,
            "journal_entry_id": journal_entry_id,
        }
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, '{}', :after_json, :request_id)"
            ),
            {
                "who": client_id,
                "what": f"customer-advance-refund.post {sales_order_id}",
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request_id,
            },
        )
        idempotency.write(connection, key, payload_hash, 201, response)
        return 201, response


def post_customer_advance_refund(
    *, payload: dict, key: str, payload_hash: str, client_id: str, request_id: str
) -> tuple[int, dict]:
    return _insert_advance_refund(payload, key, payload_hash, client_id, request_id)


def _insert_credit_note(
    payload: dict, key: str, payload_hash: str, client_id: str, request_id: str
) -> tuple[int, dict]:
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        ensure_open(connection, payload["issued_on"][:7])

        invoice = connection.execute(
            text(
                "SELECT id, total_minor, paid_minor, credited_minor, advance_applied_minor"
                " FROM invoices WHERE invoice_no = :invoice_no FOR UPDATE"
            ),
            {"invoice_no": payload["invoice_no"]},
        ).first()
        if invoice is None:
            raise ApiError(404, "INVOICE_NOT_FOUND", f"Invoice {payload['invoice_no']} tidak ada")

        tax = ppn_minor(payload["amount_minor"])
        total = payload["amount_minor"] + tax
        outstanding = (
            invoice.total_minor
            - invoice.paid_minor
            - invoice.credited_minor
            - invoice.advance_applied_minor
        )
        if total > outstanding:
            raise ApiError(
                422,
                "CREDIT_NOTE_EXCEEDS_RECEIVABLE",
                f"Credit note {total} melebihi sisa piutang {outstanding}",
            )

        journal_entry_id = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES (:period, :posted_on, :memo) RETURNING id"
            ),
            {
                "period": payload["issued_on"][:7],
                "posted_on": payload["issued_on"],
                "memo": f"CreditNote {payload['complaint_id']} untuk {payload['invoice_no']}",
            },
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                " VALUES (:entry_id, 'Retur Penjualan', :amount, 0),"
                " (:entry_id, 'PPN Keluar', :tax, 0),"
                " (:entry_id, 'Piutang', 0, :total)"
            ),
            {"entry_id": journal_entry_id, "amount": payload["amount_minor"], "tax": tax, "total": total},
        )
        credit_note_id = connection.execute(
            text(
                "INSERT INTO credit_notes (complaint_id, invoice_id, amount_minor, tax_minor,"
                " total_minor, journal_entry_id)"
                " VALUES (:complaint_id, :invoice_id, :amount_minor, :tax_minor,"
                " :total_minor, :journal_entry_id) RETURNING id"
            ),
            {
                "complaint_id": payload["complaint_id"],
                "invoice_id": invoice.id,
                "amount_minor": payload["amount_minor"],
                "tax_minor": tax,
                "total_minor": total,
                "journal_entry_id": journal_entry_id,
            },
        ).scalar_one()
        connection.execute(
            text("UPDATE invoices SET credited_minor = credited_minor + :total WHERE id = :id"),
            {"total": total, "id": invoice.id},
        )

        response = {
            "credit_note_id": credit_note_id,
            "complaint_id": payload["complaint_id"],
            "invoice_no": payload["invoice_no"],
            "issued_on": payload["issued_on"],
            "currency": "IDR",
            "amount_minor": payload["amount_minor"],
            "tax_minor": tax,
            "total_minor": total,
            "receivable_minor": outstanding - total,
            "journal_entry_id": journal_entry_id,
        }
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, '{}', :after_json, :request_id)"
            ),
            {
                "who": client_id,
                "what": f"credit-note.post {payload['complaint_id']}",
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request_id,
            },
        )
        idempotency.write(connection, key, payload_hash, 201, response)
        return 201, response


def post_credit_note(
    *, payload: dict, key: str, payload_hash: str, client_id: str, request_id: str
) -> tuple[int, dict]:
    try:
        return _insert_credit_note(payload, key, payload_hash, client_id, request_id)
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(
            409,
            "CREDIT_NOTE_EXISTS",
            f"Komplain {payload['complaint_id']} sudah punya CreditNote",
        ) from None


def aging_report(as_of: str) -> dict[str, object]:
    from shared.journal import BUCKETS

    day = date.fromisoformat(as_of)
    totals = {bucket: 0 for bucket in BUCKETS}
    customers: dict[str, dict[str, object]] = {}
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT customer_id, due_date, total_minor - paid_minor - credited_minor"
                " - advance_applied_minor AS outstanding FROM invoices"
                " WHERE total_minor - paid_minor - credited_minor"
                " - advance_applied_minor > 0"
                " ORDER BY customer_id, due_date"
            )
        ).all()
    for row in rows:
        entry = customers.setdefault(
            row.customer_id,
            {
                "customer_id": row.customer_id,
                "buckets_minor": {bucket: 0 for bucket in BUCKETS},
                "overdue_minor": 0,
                "outstanding_minor": 0,
            },
        )
        bucket = aging_bucket(row.due_date, day)
        entry["buckets_minor"][bucket] += row.outstanding
        entry["outstanding_minor"] += row.outstanding
        totals[bucket] += row.outstanding
        if row.due_date < day:
            entry["overdue_minor"] += row.outstanding
    return {
        "as_of": as_of,
        "buckets_minor": totals,
        "customers": list(customers.values()),
    }


PAYMENT_REFERENCE_TYPES = {"INVOICE", "VENDOR_BILL", "PAYROLL", "PAYROLL_PPH21", "PAYROLL_BPJS"}
PAYMENT_STATUSES = {"PENDING", "PAID", "FAILED"}


def _csv_filter(value: str | None, allowed: set[str], label: str) -> list[str]:
    if value is None or not value.strip():
        return []
    values = list(dict.fromkeys(item.strip().upper() for item in value.split(",") if item.strip()))
    invalid = [item for item in values if item not in allowed]
    if invalid:
        raise ApiError(422, f"INVALID_{label}", f"{label}: {', '.join(invalid)}")
    return values


def _paged(items: list[dict], page: int, per_page: int) -> dict:
    if page < 1 or not 1 <= per_page <= 100:
        raise ApiError(422, "INVALID_PAGINATION", "page minimal 1 dan per_page 1-100")
    start = (page - 1) * per_page
    return {
        "items": items[start : start + per_page],
        "total": len(items),
        "page": page,
        "per_page": per_page,
    }


def payment_obligations(
    *,
    reference_type: str | None = None,
    status: str = "available",
    q: str | None = None,
    sort: str = "due_date",
    page: int = 1,
    per_page: int = 20,
) -> dict:
    if status not in ("available", "pending", "all"):
        raise ApiError(422, "INVALID_STATUS", f"status: {status}")
    types = _csv_filter(reference_type, PAYMENT_REFERENCE_TYPES, "REFERENCE_TYPE")
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                """
                WITH obligations AS (
                    SELECT 'INVOICE' AS reference_type, invoice_no AS reference_id,
                           customer_id, NULL::text AS po_code, NULL::text AS period,
                           due_date, NULL::date AS bill_date, due_date AS sort_date,
                           total_minor - paid_minor - credited_minor - advance_applied_minor
                               AS outstanding_minor,
                           status AS source_status
                    FROM invoices
                    WHERE total_minor - paid_minor - credited_minor - advance_applied_minor > 0
                    UNION ALL
                    SELECT 'VENDOR_BILL', bill_no, NULL, po_code, NULL,
                           NULL::date, bill_date, bill_date,
                           payable_minor - paid_minor, status
                    FROM vendor_bills
                    WHERE payable_minor - paid_minor > 0
                    UNION ALL
                    SELECT 'PAYROLL', run_id, NULL, NULL, period,
                           NULL::date, NULL::date, (period || '-01')::date,
                           total_minor - paid_minor,
                           CASE WHEN paid_minor > 0 THEN 'PARTIALLY_PAID' ELSE 'UNPAID' END
                    FROM payroll_accruals
                    WHERE total_minor - paid_minor > 0
                    UNION ALL
                    SELECT 'PAYROLL_PPH21', run_id, NULL, NULL, period,
                           NULL::date, NULL::date, (period || '-01')::date,
                           pph21_minor - paid_pph21_minor,
                           CASE WHEN paid_pph21_minor > 0 THEN 'PARTIALLY_PAID' ELSE 'UNPAID' END
                    FROM payroll_accruals
                    WHERE pph21_minor - paid_pph21_minor > 0
                    UNION ALL
                    SELECT 'PAYROLL_BPJS', run_id, NULL, NULL, period,
                           NULL::date, NULL::date, (period || '-01')::date,
                           bpjs_minor - paid_bpjs_minor,
                           CASE WHEN paid_bpjs_minor > 0 THEN 'PARTIALLY_PAID' ELSE 'UNPAID' END
                    FROM payroll_accruals
                    WHERE bpjs_minor - paid_bpjs_minor > 0
                ), pending AS (
                    SELECT DISTINCT ON (reference_type, reference_id)
                           reference_type, reference_id, id AS payment_id, paid_on,
                           amount_minor, maker, first_checker
                    FROM payments
                    WHERE status = 'PENDING'
                    ORDER BY reference_type, reference_id, id
                )
                SELECT o.*, p.payment_id AS pending_id, p.paid_on AS pending_paid_on,
                       p.amount_minor AS pending_amount_minor, p.maker AS pending_maker,
                       p.first_checker AS pending_first_checker
                FROM obligations o
                LEFT JOIN pending p
                  ON p.reference_type = o.reference_type AND p.reference_id = o.reference_id
                """
            )
        ).all()

    entries: list[tuple[object, dict]] = []
    needle = (q or "").strip().lower()
    for row in rows:
        if types and row.reference_type not in types:
            continue
        contexts = [row.reference_id, row.customer_id or "", row.po_code or "", row.period or ""]
        if needle and not any(needle in value.lower() for value in contexts):
            continue
        pending_payment = None
        if row.pending_id is not None:
            pending_payment = {
                "payment_id": row.pending_id,
                "paid_on": row.pending_paid_on.isoformat(),
                "amount_minor": row.pending_amount_minor,
                "maker": row.pending_maker,
                "first_checker": row.pending_first_checker,
            }
        if status == "available" and pending_payment is not None:
            continue
        if status == "pending" and pending_payment is None:
            continue
        entries.append(
            (
                row.sort_date,
                {
                    "reference_type": row.reference_type,
                    "reference_id": row.reference_id,
                    "customer_id": row.customer_id,
                    "po_code": row.po_code,
                    "period": row.period,
                    "due_date": row.due_date.isoformat() if row.due_date else None,
                    "bill_date": row.bill_date.isoformat() if row.bill_date else None,
                    "outstanding_minor": row.outstanding_minor,
                    "currency": "IDR",
                    "source_status": row.source_status,
                    "pending_payment": pending_payment,
                    "available_for_recording": pending_payment is None,
                },
            )
        )

    if sort == "due_date":
        entries.sort(
            key=lambda entry: (
                entry[0] is None,
                entry[0] or date.min,
                entry[1]["reference_type"],
                entry[1]["reference_id"],
            )
        )
    elif sort == "-due_date":
        # Terbaru dulu: tanggal paling baru di atas, kewajiban tanpa tanggal tetap di bawah.
        entries.sort(
            key=lambda entry: (
                entry[0] is not None,
                entry[0] or date.min,
                entry[1]["reference_type"],
                entry[1]["reference_id"],
            ),
            reverse=True,
        )
    elif sort == "outstanding_minor":
        entries.sort(key=lambda entry: (entry[1]["outstanding_minor"], entry[1]["reference_type"], entry[1]["reference_id"]))
    elif sort == "-outstanding_minor":
        entries.sort(key=lambda entry: (-entry[1]["outstanding_minor"], entry[1]["reference_type"], entry[1]["reference_id"]))
    elif sort == "reference_id":
        entries.sort(key=lambda entry: (entry[1]["reference_id"], entry[1]["reference_type"]))
    else:
        raise ApiError(422, "INVALID_SORT", f"sort: {sort}")
    return _paged([item for _, item in entries], page, per_page)


def payment_history(
    *,
    reference_type: str | None = None,
    reference_id: str | None = None,
    status: str | None = None,
    q: str | None = None,
    sort: str = "-paid_on",
    page: int = 1,
    per_page: int = 20,
) -> dict:
    sorts = {
        "paid_on": "paid_on ASC, id ASC",
        "-paid_on": "paid_on DESC, id DESC",
        "payment_id": "id ASC",
        "-payment_id": "id DESC",
        "amount_minor": "amount_minor ASC, id ASC",
        "-amount_minor": "amount_minor DESC, id DESC",
    }
    if sort not in sorts:
        raise ApiError(422, "INVALID_SORT", f"sort: {sort}")
    if page < 1 or not 1 <= per_page <= 100:
        raise ApiError(422, "INVALID_PAGINATION", "page minimal 1 dan per_page 1-100")
    types = _csv_filter(reference_type, PAYMENT_REFERENCE_TYPES, "REFERENCE_TYPE")
    statuses = _csv_filter(status, PAYMENT_STATUSES, "STATUS")
    conditions: list[str] = []
    params: dict[str, object] = {"limit": per_page, "offset": (page - 1) * per_page}
    if types:
        conditions.append("reference_type = ANY(:reference_types)")
        params["reference_types"] = types
    if statuses:
        conditions.append("status = ANY(:statuses)")
        params["statuses"] = statuses
    if reference_id:
        conditions.append("reference_id = :reference_id")
        params["reference_id"] = reference_id
    if q and q.strip():
        conditions.append(
            "(reference_id ILIKE :q OR maker ILIKE :q OR COALESCE(checker, '') ILIKE :q"
            " OR COALESCE(first_checker, '') ILIKE :q)"
        )
        params["q"] = f"%{q.strip()}%"
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    with engine.connect() as connection:
        total = connection.execute(text(f"SELECT COUNT(*) FROM payments{where}"), params).scalar_one()
        rows = connection.execute(
            text(
                "SELECT id, reference_type, reference_id, paid_on, currency, amount_minor,"
                " status, maker, checker, first_checker, first_approved_at, approved_at,"
                f" journal_entry_id, created_at FROM payments{where}"
                f" ORDER BY {sorts[sort]} LIMIT :limit OFFSET :offset"
            ),
            params,
        ).all()
    items = [
        {
            "payment_id": row.id,
            "reference_type": row.reference_type,
            "reference_id": row.reference_id,
            "paid_on": row.paid_on.isoformat(),
            "currency": row.currency,
            "amount_minor": row.amount_minor,
            "status": row.status,
            "maker": row.maker,
            "checker": row.checker,
            "first_checker": row.first_checker,
            "first_approved_at": row.first_approved_at.isoformat() if row.first_approved_at else None,
            "approved_at": row.approved_at.isoformat() if row.approved_at else None,
            "journal_entry_id": row.journal_entry_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
    return {"items": items, "total": total, "page": page, "per_page": per_page}


def _insert_payment(
    payload: dict, key: str, payload_hash: str, maker: str, request_id: str
) -> tuple[int, dict]:
    reference_type = payload["reference_type"]
    reference_id = payload["reference_id"]
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        ensure_open(connection, payload["paid_on"][:7])

        invoice_id = vendor_bill_id = payroll_id = None
        if reference_type == "INVOICE":
            row = connection.execute(
                text(
                    "SELECT id, total_minor, paid_minor, credited_minor,"
                    " advance_applied_minor FROM invoices"
                    " WHERE invoice_no = :id FOR UPDATE"
                ),
                {"id": reference_id},
            ).first()
            if row is None:
                raise ApiError(404, "INVOICE_NOT_FOUND", f"Invoice {reference_id} tidak ada")
            outstanding = (
                row.total_minor
                - row.paid_minor
                - row.credited_minor
                - row.advance_applied_minor
            )
            invoice_id = row.id
        elif reference_type == "VENDOR_BILL":
            row = connection.execute(
                text(
                    "SELECT id, payable_minor, paid_minor FROM vendor_bills"
                    " WHERE bill_no = :id FOR UPDATE"
                ),
                {"id": reference_id},
            ).first()
            if row is None:
                raise ApiError(404, "VENDOR_BILL_NOT_FOUND", f"Bill {reference_id} tidak ada")
            outstanding = row.payable_minor - row.paid_minor
            vendor_bill_id = row.id
        elif reference_type == "PAYROLL":
            row = connection.execute(
                text(
                    "SELECT id, total_minor, paid_minor FROM payroll_accruals"
                    " WHERE run_id = :id FOR UPDATE"
                ),
                {"id": reference_id},
            ).first()
            if row is None:
                raise ApiError(404, "PAYROLL_NOT_FOUND", f"Payroll {reference_id} tidak ada")
            outstanding = row.total_minor - row.paid_minor
            payroll_id = row.id
        elif reference_type in ("PAYROLL_PPH21", "PAYROLL_BPJS"):
            row = connection.execute(
                text(
                    "SELECT id, pph21_minor, paid_pph21_minor, bpjs_minor,"
                    " paid_bpjs_minor FROM payroll_accruals WHERE run_id = :id FOR UPDATE"
                ),
                {"id": reference_id},
            ).first()
            if row is None:
                raise ApiError(404, "PAYROLL_NOT_FOUND", f"Payroll {reference_id} tidak ada")
            if reference_type == "PAYROLL_PPH21":
                outstanding = row.pph21_minor - row.paid_pph21_minor
            else:
                outstanding = row.bpjs_minor - row.paid_bpjs_minor
            payroll_id = row.id
        else:
            raise ApiError(
                422,
                "REFERENCE_TYPE_UNSUPPORTED",
                f"reference_type {reference_type} tidak didukung",
            )
        pending = connection.execute(
            text(
                "SELECT id FROM payments WHERE reference_type = :reference_type"
                " AND reference_id = :reference_id AND status = 'PENDING' ORDER BY id LIMIT 1"
            ),
            {"reference_type": reference_type, "reference_id": reference_id},
        ).first()
        if pending is not None:
            raise ApiError(
                409,
                "PAYMENT_PENDING_EXISTS",
                f"{reference_type} {reference_id} masih memiliki pembayaran pending #{pending.id}",
            )
        if payload["amount_minor"] > outstanding:
            raise ApiError(
                422,
                "PAYMENT_EXCEEDS_RECEIVABLE",
                f"Pembayaran {payload['amount_minor']} melebihi sisa {outstanding}",
            )
        if reference_type == "VENDOR_BILL" and payload["amount_minor"] != outstanding:
            raise ApiError(
                422,
                "PAYMENT_PARTIAL_UNSUPPORTED",
                f"Kontrak pembayaran vendor penuh per invoice: {reference_id}"
                f" bersisa {outstanding}, bukan {payload['amount_minor']}",
            )

        payment_id = connection.execute(
            text(
                "INSERT INTO payments (reference_type, reference_id, invoice_id,"
                " vendor_bill_id, payroll_id, paid_on, amount_minor, maker)"
                " VALUES (:reference_type, :reference_id, :invoice_id, :vendor_bill_id,"
                " :payroll_id, :paid_on, :amount_minor, :maker) RETURNING id"
            ),
            {
                "reference_type": reference_type,
                "reference_id": reference_id,
                "invoice_id": invoice_id,
                "vendor_bill_id": vendor_bill_id,
                "payroll_id": payroll_id,
                "paid_on": payload["paid_on"],
                "amount_minor": payload["amount_minor"],
                "maker": maker,
            },
        ).scalar_one()

        response = {
            "payment_id": payment_id,
            "reference_type": reference_type,
            "reference_id": reference_id,
            "status": "PENDING",
            "paid_on": payload["paid_on"],
            "currency": "IDR",
            "amount_minor": payload["amount_minor"],
            "maker": maker,
        }
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, '{}', :after_json, :request_id)"
            ),
            {
                "who": maker,
                "what": f"payment.create {payment_id}",
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request_id,
            },
        )
        idempotency.write(connection, key, payload_hash, 201, response)
        return 201, response


def post_payment(
    *, payload: dict, key: str, payload_hash: str, maker: str, request_id: str
) -> tuple[int, dict]:
    try:
        status, response = _insert_payment(payload, key, payload_hash, maker, request_id)
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(409, "PAYMENT_EXISTS", "Pembayaran sudah tercatat") from None
    events.publish(
        "payment.created", {"payment_id": response.get("payment_id"), "status": response.get("status")}
    )
    return status, response


def _approve(
    payment_id: int,
    key: str,
    payload_hash: str,
    checker: str,
    request_id: str,
) -> tuple[int, dict, list[int]]:
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored[0], stored[1], []

        payment = connection.execute(
            text(
                "SELECT id, reference_type, reference_id, invoice_id, vendor_bill_id,"
                " payroll_id, paid_on, amount_minor, status, maker, first_checker,"
                " first_approved_at"
                " FROM payments WHERE id = :id FOR UPDATE"
            ),
            {"id": payment_id},
        ).first()
        if payment is None:
            raise ApiError(404, "PAYMENT_NOT_FOUND", f"Pembayaran {payment_id} tidak ada")
        if payment.status != "PENDING":
            raise ApiError(
                409, "PAYMENT_NOT_PENDING", f"Pembayaran {payment_id} berstatus {payment.status}"
            )
        if payment.maker == checker:
            raise ApiError(
                422, "SELF_APPROVAL", "Maker tidak boleh menyetujui pembayarannya sendiri"
            )
        ensure_open(connection, payment.paid_on.isoformat()[:7])

        if payment.amount_minor > SECOND_APPROVER_THRESHOLD_MINOR:
            if not payment.first_checker:
                first_approved_at = connection.execute(
                    text(
                        "UPDATE payments SET first_checker = :checker,"
                        " first_approved_at = now() WHERE id = :id RETURNING first_approved_at"
                    ),
                    {"checker": checker, "id": payment_id},
                ).scalar_one()
                response = {
                    "payment_id": payment_id,
                    "reference_type": payment.reference_type,
                    "reference_id": payment.reference_id,
                    "status": "PENDING",
                    "paid_on": payment.paid_on.isoformat(),
                    "currency": "IDR",
                    "amount_minor": payment.amount_minor,
                    "maker": payment.maker,
                    "checker": checker,
                    "approved_at": None,
                    "approval_level": 1,
                    "requires_second_approval": True,
                    "first_checker": checker,
                    "first_approved_at": first_approved_at.isoformat(),
                }
                connection.execute(
                    text(
                        "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                        " VALUES (:who, :what, :before_json, :after_json, :request_id)"
                    ),
                    {
                        "who": checker,
                        "what": f"payment.first_approve {payment_id}",
                        "before_json": json.dumps({"status": "PENDING"}),
                        "after_json": json.dumps(response, sort_keys=True),
                        "request_id": request_id,
                    },
                )
                idempotency.write(connection, key, payload_hash, 200, response)
                return 200, response, []
            if checker == payment.first_checker:
                raise ApiError(
                    422,
                    "SELF_APPROVAL",
                    "Checker kedua harus berbeda dari checker pertama",
                )

        attempt_ids: list[int] = []
        reference_status = ""
        extra: dict[str, object] = {}
        if payment.reference_type == "INVOICE":
            invoice = connection.execute(
                text(
                    "SELECT id, invoice_no, sales_order_id, total_minor, paid_minor,"
                    " credited_minor, advance_applied_minor FROM invoices"
                    " WHERE id = :id FOR UPDATE"
                ),
                {"id": payment.invoice_id},
            ).one()
            outstanding = (
                invoice.total_minor
                - invoice.paid_minor
                - invoice.credited_minor
                - invoice.advance_applied_minor
            )
            if payment.amount_minor > outstanding:
                raise ApiError(
                    422,
                    "PAYMENT_EXCEEDS_RECEIVABLE",
                    f"Pembayaran {payment.amount_minor} melebihi sisa {outstanding}",
                )
            reference_status = (
                "PAID" if outstanding - payment.amount_minor <= 0 else "PARTIALLY_PAID"
            )
            journal_entry_id = connection.execute(
                text(
                    "INSERT INTO journal_entries (period, posted_on, memo)"
                    " VALUES (:period, :posted_on, :memo) RETURNING id"
                ),
                {
                    "period": payment.paid_on.isoformat()[:7],
                    "posted_on": payment.paid_on,
                    "memo": f"Payment {payment_id} untuk {invoice.invoice_no}",
                },
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, 'Kas', :amount, 0),"
                    " (:entry_id, 'Piutang', 0, :amount)"
                ),
                {"entry_id": journal_entry_id, "amount": payment.amount_minor},
            )
            connection.execute(
                text(
                    "UPDATE invoices SET paid_minor = paid_minor + :amount, status = :status"
                    " WHERE id = :id"
                ),
                {
                    "amount": payment.amount_minor,
                    "status": reference_status,
                    "id": invoice.id,
                },
            )
            attempt_ids.append(
                _enqueue_invoice_callback(
                    connection,
                    invoice_no=invoice.invoice_no,
                    sales_order_id=invoice.sales_order_id,
                    status=payment_status(reference_status),
                    paid_minor=payment.amount_minor,
                    outstanding_minor=outstanding - payment.amount_minor,
                    request_id=request_id,
                    payment_id=payment_id,
                )
            )
            if reference_status == "PAID":
                attempt_ids.append(
                    _enqueue_sales_order_completion(
                        connection,
                        sales_order_id=invoice.sales_order_id,
                        request_id=request_id,
                        payment_id=payment_id,
                    )
                )
            extra["invoice_status"] = reference_status
        elif payment.reference_type == "VENDOR_BILL":
            bill = connection.execute(
                text(
                    "SELECT id, bill_no, payable_minor, paid_minor FROM vendor_bills"
                    " WHERE id = :id FOR UPDATE"
                ),
                {"id": payment.vendor_bill_id},
            ).one()
            outstanding = bill.payable_minor - bill.paid_minor
            if payment.amount_minor > outstanding:
                raise ApiError(
                    422,
                    "PAYMENT_EXCEEDS_RECEIVABLE",
                    f"Pembayaran {payment.amount_minor} melebihi sisa {outstanding}",
                )
            if payment.amount_minor != outstanding:
                raise ApiError(
                    422,
                    "PAYMENT_PARTIAL_UNSUPPORTED",
                    f"Kontrak pembayaran vendor penuh per invoice: {bill.bill_no}"
                    f" bersisa {outstanding}, bukan {payment.amount_minor}",
                )
            new_paid = bill.paid_minor + payment.amount_minor
            reference_status = "PAID" if new_paid >= bill.payable_minor else "MATCHED"
            journal_entry_id = connection.execute(
                text(
                    "INSERT INTO journal_entries (period, posted_on, memo)"
                    " VALUES (:period, :posted_on, :memo) RETURNING id"
                ),
                {
                    "period": payment.paid_on.isoformat()[:7],
                    "posted_on": payment.paid_on,
                    "memo": f"Payment {payment_id} untuk bill {bill.bill_no}",
                },
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, 'Utang Usaha', :amount, 0),"
                    " (:entry_id, 'Kas', 0, :amount)"
                ),
                {"entry_id": journal_entry_id, "amount": payment.amount_minor},
            )
            connection.execute(
                text(
                    "UPDATE vendor_bills SET paid_minor = paid_minor + :amount,"
                    " status = :status WHERE id = :id"
                ),
                {"amount": payment.amount_minor, "status": reference_status, "id": bill.id},
            )
            attempt_ids.append(
                callbacks.enqueue(
                    connection,
                    target="SCM",
                    url=(
                        f"{callbacks.scm_base_url()}/api/v1/external/vendor-bills/"
                        f"{bill.bill_no}/status"
                    ),
                    payload={
                        "bill_no": bill.bill_no,
                        "status": "PAID" if reference_status == "PAID" else "UNPAID",
                        "payable_minor": bill.payable_minor,
                        "currency": "IDR",
                    },
                    key=f"vendor-bill:{bill.bill_no}:payment:{payment_id}",
                    request_id=request_id,
                    payment_id=payment_id,
                )
            )
        elif payment.reference_type in ("PAYROLL_PPH21", "PAYROLL_BPJS"):
            payroll = connection.execute(
                text(
                    "SELECT id, run_id, pph21_minor, paid_pph21_minor, bpjs_minor,"
                    " paid_bpjs_minor FROM payroll_accruals WHERE id = :id FOR UPDATE"
                ),
                {"id": payment.payroll_id},
            ).one()
            if payment.reference_type == "PAYROLL_PPH21":
                liability = payroll.pph21_minor
                paid = payroll.paid_pph21_minor
                account = "Utang PPh 21"
                column = "paid_pph21_minor"
            else:
                liability = payroll.bpjs_minor
                paid = payroll.paid_bpjs_minor
                account = "Utang BPJS"
                column = "paid_bpjs_minor"
            outstanding = liability - paid
            if payment.amount_minor > outstanding:
                raise ApiError(
                    422,
                    "PAYMENT_EXCEEDS_RECEIVABLE",
                    f"Pembayaran {payment.amount_minor} melebihi sisa {outstanding}",
                )
            new_paid = paid + payment.amount_minor
            reference_status = "PAID" if new_paid >= liability else "PARTIAL"
            journal_entry_id = connection.execute(
                text(
                    "INSERT INTO journal_entries (period, posted_on, memo)"
                    " VALUES (:period, :posted_on, :memo) RETURNING id"
                ),
                {
                    "period": payment.paid_on.isoformat()[:7],
                    "posted_on": payment.paid_on,
                    "memo": f"Payment {payment_id} untuk {payment.reference_type}"
                    f" {payroll.run_id}",
                },
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, :account, :amount, 0),"
                    " (:entry_id, 'Kas', 0, :amount)"
                ),
                {
                    "entry_id": journal_entry_id,
                    "account": account,
                    "amount": payment.amount_minor,
                },
            )
            connection.execute(
                text(
                    f"UPDATE payroll_accruals SET {column} = {column} + :amount"
                    " WHERE id = :id"
                ),
                {"amount": payment.amount_minor, "id": payroll.id},
            )
            extra["remittance_status"] = reference_status
        elif payment.reference_type == "PAYROLL":
            payroll = connection.execute(
                text(
                    "SELECT id, run_id, period, total_minor, paid_minor FROM payroll_accruals"
                    " WHERE id = :id FOR UPDATE"
                ),
                {"id": payment.payroll_id},
            ).one()
            outstanding = payroll.total_minor - payroll.paid_minor
            if payment.amount_minor > outstanding:
                raise ApiError(
                    422,
                    "PAYMENT_EXCEEDS_RECEIVABLE",
                    f"Pembayaran {payment.amount_minor} melebihi sisa {outstanding}",
                )
            new_paid = payroll.paid_minor + payment.amount_minor
            reference_status = "PAID" if new_paid >= payroll.total_minor else "POSTED"
            journal_entry_id = connection.execute(
                text(
                    "INSERT INTO journal_entries (period, posted_on, memo)"
                    " VALUES (:period, :posted_on, :memo) RETURNING id"
                ),
                {
                    "period": payment.paid_on.isoformat()[:7],
                    "posted_on": payment.paid_on,
                    "memo": f"Payment {payment_id} untuk payroll {payroll.run_id}",
                },
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, 'Utang Gaji', :amount, 0),"
                    " (:entry_id, 'Kas', 0, :amount)"
                ),
                {"entry_id": journal_entry_id, "amount": payment.amount_minor},
            )
            connection.execute(
                text(
                    "UPDATE payroll_accruals SET paid_minor = paid_minor + :amount,"
                    " status = :status WHERE id = :id"
                ),
                {"amount": payment.amount_minor, "status": reference_status, "id": payroll.id},
            )
            attempt_ids.append(
                callbacks.enqueue(
                    connection,
                    target="HRM",
                    url=(
                        f"{callbacks.hrm_base_url()}/api/v1/external/payroll/"
                        f"{payroll.run_id}/payment-callback"
                    ),
                    payload={
                        "payment_status": "PAID" if reference_status == "PAID" else "UNPAID",
                        "finance_ref": f"FIN-{payroll.run_id}",
                        "amount_minor": payment.amount_minor,
                        "currency": "IDR",
                        "note": f"Pembayaran payroll {payroll.run_id}",
                    },
                    key=f"payroll-payment:{payment_id}",
                    request_id=request_id,
                    payment_id=payment_id,
                )
            )
        else:
            raise ApiError(
                422,
                "REFERENCE_TYPE_UNSUPPORTED",
                f"reference_type {payment.reference_type} tidak didukung",
            )

        approved_at = connection.execute(
            text(
                "UPDATE payments SET status = 'PAID', checker = :checker,"
                " approved_at = now(), journal_entry_id = :journal_entry_id"
                " WHERE id = :id RETURNING approved_at"
            ),
            {"checker": checker, "journal_entry_id": journal_entry_id, "id": payment_id},
        ).scalar_one()
        response = {
            "payment_id": payment_id,
            "reference_type": payment.reference_type,
            "reference_id": payment.reference_id,
            "status": "PAID",
            "paid_on": payment.paid_on.isoformat(),
            "currency": "IDR",
            "amount_minor": payment.amount_minor,
            "maker": payment.maker,
            "checker": checker,
            "approved_at": approved_at.isoformat(),
            "reference_status": reference_status,
            "journal_entry_id": journal_entry_id,
            **extra,
        }
        if payment.amount_minor > SECOND_APPROVER_THRESHOLD_MINOR:
            response["approval_level"] = 2
            response["requires_second_approval"] = False
            response["first_checker"] = payment.first_checker
        else:
            response["approval_level"] = 1
            response["requires_second_approval"] = False
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, :before_json, :after_json, :request_id)"
            ),
            {
                "who": checker,
                "what": f"payment.approve {payment_id}",
                "before_json": json.dumps({"status": "PENDING"}),
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request_id,
            },
        )
        idempotency.write(connection, key, payload_hash, 200, response)
        return 200, response, attempt_ids


def approve_payment(
    *, payment_id: int, key: str, payload_hash: str, checker: str, request_id: str
) -> tuple[int, dict]:
    try:
        status, response, attempt_ids = _approve(
            payment_id, key, payload_hash, checker, request_id
        )
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(409, "PAYMENT_NOT_PENDING", "Pembayaran sudah diproses") from None
    for attempt_id in attempt_ids:
        callbacks.attempt(attempt_id)
    data: dict[str, object] = {"payment_id": payment_id, "status": response.get("status")}
    if "approval_level" in response:
        data["approval_level"] = response["approval_level"]
    events.publish("payment.updated", data)
    return status, response
