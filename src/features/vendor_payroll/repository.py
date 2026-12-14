"""PO/GR, vendor bill, konsumsi, biaya produksi, dan vendor debit note."""

from __future__ import annotations

import json

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from features.budget import repository as budget_repository
from features.order_to_cash import callbacks
from features.order_to_cash.service import ppn_minor
from features.vendor_payroll import scm_state
from features.vendor_payroll.service import (
    BusinessRuleError,
    consignment_recognition,
    po_total,
    three_way_match,
    validate_payroll_total,
)
from shared import idempotency
from shared.db import engine
from shared.errors import ApiError
from shared.periods import ensure_open


def _audit(connection, who: str, what: str, response: dict, request_id: str) -> None:
    connection.execute(
        text(
            "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
            " VALUES (:who, :what, '{}', :after_json, :request_id)"
        ),
        {
            "who": who,
            "what": what,
            "after_json": json.dumps(response, sort_keys=True),
            "request_id": request_id,
        },
    )


def post_purchase_order(
    *, payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict]:
    po_code = payload["po_code"]
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            # Kiriman ulang setelah restart: isi lagi cermin yang hilang dari payload asli.
            scm_state.put_purchase_order(
                po_code,
                {"supplier_code": payload["supplier_code"], "items": payload["items"],
                 "total_minor": po_total(payload["items"])},
                connection=connection,
            )
            return stored
        if scm_state.get_purchase_order(po_code) is not None:
            raise ApiError(409, "PO_EXISTS", f"PO {po_code} sudah ada")
        total = po_total(payload["items"])
        reservation = budget_repository.reserve(
            connection,
            kind="MATERIAL",
            external_ref=po_code,
            cost_center=payload["cost_center"],
            period=payload["period"],
            amount_minor=total,
            auto_approval_minor=250_000_000,
            reuse=True,
        )
        response = {
            "po_code": po_code,
            "total_minor": total,
            "status": "RECEIVED",
            "budget_reservation_id": reservation["reservation_id"],
            "remaining_minor": reservation["remaining_minor"],
        }
        _audit(connection, actor, f"purchase-order.post {po_code}", response, request_id)
        idempotency.write(connection, key, payload_hash, 201, response)
        scm_state.put_purchase_order(
            po_code,
            {
                "supplier_code": payload["supplier_code"],
                "items": payload["items"],
                "total_minor": total,
            },
            connection=connection,
        )
    return 201, response


def post_goods_receipt(
    *, payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict]:
    gr_code = payload["gr_code"]
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            # Kiriman ulang setelah restart: pulihkan cermin GR dari payload asli.
            scm_state.put_goods_receipt(
                gr_code,
                {"po_code": payload["po_code"], "items": payload["items"],
                 "ownership": payload["ownership"]},
                connection=connection,
            )
            return stored
        if scm_state.get_goods_receipt(gr_code) is not None:
            raise ApiError(409, "GR_EXISTS", f"GR {gr_code} sudah ada")
        order = scm_state.get_purchase_order(payload["po_code"])
        if order is None:
            raise ApiError(404, "PO_NOT_FOUND", f"PO {payload['po_code']} tidak ada")
        ordered = {
            item["item_code"]: (item["qty"], item["unit_price_minor"])
            for item in order["items"]
        }
        for item in payload["items"]:
            code = item["item_code"]
            if code not in ordered:
                raise ApiError(422, "GOODS_RECEIPT_MISMATCH", f"{code} tidak ada di PO")
            qty, price = ordered[code]
            if item["qty"] > qty or item["unit_price_minor"] != price:
                raise ApiError(
                    422, "GOODS_RECEIPT_MISMATCH", f"Selisih kuantitas atau harga pada {code}"
                )
        response = {
            "gr_code": gr_code,
            "po_code": payload["po_code"],
            "status": "RECEIVED",
            "ownership": payload["ownership"],
        }
        _audit(connection, actor, f"goods-receipt.post {gr_code}", response, request_id)
        idempotency.write(connection, key, payload_hash, 201, response)
        scm_state.put_goods_receipt(
            gr_code,
            {"po_code": payload["po_code"], "items": payload["items"],
             "ownership": payload["ownership"]},
            connection=connection,
        )
    return 201, response


def _insert_vendor_bill(
    payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict, int | None]:
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored[0], stored[1], None
        ensure_open(connection, payload["bill_date"][:7])

        order = scm_state.get_purchase_order(payload["po_code"])
        receipt = scm_state.get_goods_receipt(payload["gr_code"])
        if order is None or receipt is None:
            raise ApiError(404, "PO_OR_GR_NOT_FOUND", "PO atau GR tidak ada")
        if receipt["ownership"] == "SUPPLIER":
            raise ApiError(
                422,
                "CONSIGNMENT_REQUIRES_CONSUMPTION",
                "Konsinyasi baru diakui saat konsumsi",
            )
        try:
            subtotal = three_way_match(order["items"], receipt["items"], payload["items"])
        except BusinessRuleError as exc:
            raise ApiError(422, exc.code, exc.message) from None
        tax = ppn_minor(subtotal)
        payable = subtotal + tax
        bill_no = payload["supplier_invoice_no"]

        journal_entry_id = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES (:period, :posted_on, :memo) RETURNING id"
            ),
            {
                "period": payload["bill_date"][:7],
                "posted_on": payload["bill_date"],
                "memo": f"Vendor bill {bill_no}",
            },
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                " VALUES (:entry_id, 'Persediaan', :subtotal, 0),"
                " (:entry_id, 'PPN Masukan', :tax, 0),"
                " (:entry_id, 'Utang Usaha', 0, :payable)"
            ),
            {"entry_id": journal_entry_id, "subtotal": subtotal, "tax": tax, "payable": payable},
        )
        connection.execute(
            text(
                "INSERT INTO vendor_bills (bill_no, supplier_invoice_no, po_code, bill_date,"
                " subtotal_minor, tax_minor, payable_minor, journal_entry_id)"
                " VALUES (:bill_no, :supplier_invoice_no, :po_code, :bill_date, :subtotal,"
                " :tax, :payable, :journal_entry_id)"
            ),
            {
                "bill_no": bill_no,
                "supplier_invoice_no": bill_no,
                "po_code": payload["po_code"],
                "bill_date": payload["bill_date"],
                "subtotal": subtotal,
                "tax": tax,
                "payable": payable,
                "journal_entry_id": journal_entry_id,
            },
        )
        budget_repository.release(connection, kind="MATERIAL", external_ref=payload["po_code"])

        response = {
            "bill_no": bill_no,
            "po_code": payload["po_code"],
            "status": "MATCHED",
            "subtotal_minor": subtotal,
            "ppn_minor": tax,
            "payable_minor": payable,
            "budget_released_minor": subtotal,
            "journal_entry_id": journal_entry_id,
        }
        attempt_id = callbacks.enqueue(
            connection,
            target="SCM",
            url=(
                f"{callbacks.scm_base_url()}/api/v1/external/vendor-bills/"
                f"{bill_no}/status"
            ),
            payload={
                "bill_no": bill_no,
                "status": "UNPAID",
                "payable_minor": payable,
                "currency": "IDR",
            },
            key=f"vendor-bill:{bill_no}:created",
            request_id=request_id,
        )
        _audit(connection, actor, f"vendor-bill.post {bill_no}", response, request_id)
        idempotency.write(connection, key, payload_hash, 201, response)
        return 201, response, attempt_id


def post_vendor_bill(
    *, payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict]:
    try:
        status, response, attempt_id = _insert_vendor_bill(
            payload, key, payload_hash, actor, request_id
        )
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(
            409, "VENDOR_BILL_EXISTS", f"Bill {payload['supplier_invoice_no']} sudah ada"
        ) from None
    if attempt_id is not None:
        callbacks.attempt(attempt_id)
    return status, response


def post_material_consumption(
    *, payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict]:
    try:
        with engine.begin() as connection:
            stored = idempotency.read(connection, key, payload_hash)
            if stored is not None:
                return stored
            ensure_open(connection, payload["consumption_date"][:7])
            order = scm_state.get_purchase_order(payload["po_code"])
            receipt = scm_state.get_goods_receipt(payload["gr_code"])
            if order is None or receipt is None:
                raise ApiError(404, "PO_OR_GR_NOT_FOUND", "PO atau GR tidak ada")
            if receipt["ownership"] != "SUPPLIER":
                raise ApiError(422, "NOT_CONSIGNMENT", "GR bukan konsinyasi")
            try:
                calc = consignment_recognition(
                    order["items"],
                    receipt["items"],
                    payload["item_code"],
                    payload["qty"],
                    payload["unit_price_minor"],
                )
            except BusinessRuleError as exc:
                raise ApiError(422, exc.code, exc.message) from None

            journal_entry_id = connection.execute(
                text(
                    "INSERT INTO journal_entries (period, posted_on, memo)"
                    " VALUES (:period, :posted_on, :memo) RETURNING id"
                ),
                {
                    "period": payload["consumption_date"][:7],
                    "posted_on": payload["consumption_date"],
                    "memo": f"Material consumption {payload['consumption_id']}",
                },
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, 'HPP', :amount, 0),"
                    " (:entry_id, 'PPN Masukan', :tax, 0),"
                    " (:entry_id, 'Utang Usaha', 0, :payable)"
                ),
                {
                    "entry_id": journal_entry_id,
                    "amount": calc["amount_minor"],
                    "tax": calc["ppn_minor"],
                    "payable": calc["payable_minor"],
                },
            )
            connection.execute(
                text(
                    "INSERT INTO material_consumptions (consumption_id, po_code, gr_code,"
                    " item_code, qty, unit_price_minor, amount_minor, tax_minor,"
                    " payable_minor, consumption_date, journal_entry_id)"
                    " VALUES (:consumption_id, :po_code, :gr_code, :item_code, :qty,"
                    " :unit_price_minor, :amount_minor, :tax_minor, :payable_minor,"
                    " :consumption_date, :journal_entry_id)"
                ),
                {
                    **payload,
                    "amount_minor": calc["amount_minor"],
                    "tax_minor": calc["ppn_minor"],
                    "payable_minor": calc["payable_minor"],
                    "journal_entry_id": journal_entry_id,
                },
            )
            budget_repository.release(
                connection, kind="MATERIAL", external_ref=payload["po_code"]
            )
            response = {
                "consumption_id": payload["consumption_id"],
                "status": "RECOGNIZED",
                **calc,
                "journal_entry_id": journal_entry_id,
            }
            _audit(
                connection,
                actor,
                f"material-consumption.post {payload['consumption_id']}",
                response,
                request_id,
            )
            idempotency.write(connection, key, payload_hash, 201, response)
            return 201, response
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(
            409, "CONSUMPTION_EXISTS", f"Konsumsi {payload['consumption_id']} sudah ada"
        ) from None


def post_production_cost(
    *, payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict]:
    try:
        with engine.begin() as connection:
            stored = idempotency.read(connection, key, payload_hash)
            if stored is not None:
                return stored
            ensure_open(connection, payload["recorded_on"][:7])
            connection.execute(
                text(
                    "INSERT INTO production_costs (order_code, amount_minor, recorded_on)"
                    " VALUES (:order_code, :amount_minor, :recorded_on)"
                ),
                payload,
            )
            response = {
                "order_code": payload["order_code"],
                "amount_minor": payload["amount_minor"],
                "status": "RECORDED",
            }
            _audit(
                connection,
                actor,
                f"production-cost.post {payload['order_code']}",
                response,
                request_id,
            )
            idempotency.write(connection, key, payload_hash, 201, response)
            return 201, response
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(
            409, "PRODUCTION_COST_EXISTS", f"Biaya {payload['order_code']} sudah ada"
        ) from None


def credit_note_total(complaint_id: str) -> int | None:
    """Total credit note komplain; None bila CRM belum menerbitkannya."""
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT total_minor FROM credit_notes WHERE complaint_id = :id"),
            {"id": complaint_id},
        ).first()
    return None if row is None else int(row.total_minor)


def _insert_vendor_debit_note(
    payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict, int | None]:
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored[0], stored[1], None
        ensure_open(connection, payload["issued_on"][:7])
        credit_note = connection.execute(
            text("SELECT total_minor FROM credit_notes WHERE complaint_id = :id"),
            {"id": payload["complaint_id"]},
        ).first()
        if credit_note is None:
            raise ApiError(
                422,
                "COMPLAINT_NOT_APPROVED",
                f"Komplain {payload['complaint_id']} belum disetujui",
            )
        amount = credit_note.total_minor
        debit_note_no = f"VDN-{payload['complaint_id'].split('-')[-1]}"
        connection.execute(
            text(
                "INSERT INTO vendor_debit_notes (debit_note_no, complaint_id,"
                " supplier_code, lot_no, amount_minor, issued_on)"
                " VALUES (:debit_note_no, :complaint_id, :supplier_code, :lot_no,"
                " :amount, :issued_on)"
            ),
            {
                "debit_note_no": debit_note_no,
                **payload,
                "amount": amount,
            },
        )
        response = {
            "debit_note_no": debit_note_no,
            "complaint_id": payload["complaint_id"],
            "status": "ISSUED",
            "amount_minor": amount,
            "currency": "IDR",
        }
        attempt_id = callbacks.enqueue(
            connection,
            target="SCM",
            url=(
                f"{callbacks.scm_base_url()}/api/v1/external/vendor-debit-notes/"
                f"{debit_note_no}"
            ),
            payload={
                "lot_no": payload["lot_no"],
                "supplier_code": payload["supplier_code"],
                "amount_minor": amount,
                "currency": "IDR",
            },
            key=f"vendor-debit-note:{payload['complaint_id']}",
            request_id=request_id,
        )
        _audit(connection, actor, f"vendor-debit-note.post {debit_note_no}", response, request_id)
        idempotency.write(connection, key, payload_hash, 201, response)
        return 201, response, attempt_id


def post_vendor_debit_note(
    *, payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict]:
    try:
        status, response, attempt_id = _insert_vendor_debit_note(
            payload, key, payload_hash, actor, request_id
        )
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(
            409, "VENDOR_DEBIT_NOTE_EXISTS", "Vendor debit note sudah ada"
        ) from None
    if attempt_id is not None:
        callbacks.attempt(attempt_id)
    return status, response



def post_payroll_accrual(
    *, payload: dict, key: str, payload_hash: str, actor: str, request_id: str
) -> tuple[int, dict]:
    try:
        with engine.begin() as connection:
            stored = idempotency.read(connection, key, payload_hash)
            if stored is not None:
                return stored
            ensure_open(connection, payload["period"])
            try:
                total = validate_payroll_total(payload["lines"], payload["total_minor"])
            except BusinessRuleError as exc:
                raise ApiError(422, exc.code, exc.message) from None

            journal_entry_id = connection.execute(
                text(
                    "INSERT INTO journal_entries (period, posted_on, memo)"
                    " VALUES (:period, :posted_on, :memo) RETURNING id"
                ),
                {
                    "period": payload["period"],
                    "posted_on": f"{payload['period']}-28",
                    "memo": f"Payroll accrual {payload['payroll_run_id']}",
                },
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, 'Beban Gaji', :amount, 0)"
                ),
                [
                    {"entry_id": journal_entry_id, "amount": line["gross_minor"]}
                    for line in payload["lines"]
                ],
            )
            credits = [
                {"entry_id": journal_entry_id, "account": "Utang Gaji", "amount": total}
            ]
            if payload["pph21_minor"]:
                credits.append(
                    {
                        "entry_id": journal_entry_id,
                        "account": "Utang PPh 21",
                        "amount": payload["pph21_minor"],
                    }
                )
            if payload["bpjs_minor"]:
                credits.append(
                    {
                        "entry_id": journal_entry_id,
                        "account": "Utang BPJS",
                        "amount": payload["bpjs_minor"],
                    }
                )
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, :account, 0, :amount)"
                ),
                credits,
            )
            payroll_id = connection.execute(
                text(
                    "INSERT INTO payroll_accruals (run_id, period, total_minor,"
                    " gross_minor, pph21_minor, bpjs_minor, journal_entry_id)"
                    " VALUES (:run_id, :period, :total, :gross, :pph21, :bpjs,"
                    " :journal_entry_id) RETURNING id"
                ),
                {
                    "run_id": payload["payroll_run_id"],
                    "period": payload["period"],
                    "total": total,
                    "gross": payload["gross_minor"],
                    "pph21": payload["pph21_minor"],
                    "bpjs": payload["bpjs_minor"],
                    "journal_entry_id": journal_entry_id,
                },
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO payroll_accrual_lines (payroll_id, cost_center, amount_minor,"
                    " gross_minor, pph21_minor, bpjs_minor)"
                    " VALUES (:payroll_id, :cost_center, :amount_minor, :gross_minor,"
                    " :pph21_minor, :bpjs_minor)"
                ),
                [
                    {
                        "payroll_id": payroll_id,
                        "cost_center": line["cost_center"],
                        "amount_minor": line["amount_minor"],
                        "gross_minor": line["gross_minor"],
                        "pph21_minor": line["pph21_minor"],
                        "bpjs_minor": line["bpjs_minor"],
                    }
                    for line in payload["lines"]
                ],
            )
            for line in payload["lines"]:
                budget_repository.release(
                    connection,
                    kind="SALARY",
                    cost_center=line["cost_center"],
                    period=payload["period"],
                )
            response = {
                "run_id": payload["payroll_run_id"],
                "status": "POSTED",
                "period": payload["period"],
                "total_minor": total,
                "gross_minor": payload["gross_minor"],
                "pph21_minor": payload["pph21_minor"],
                "bpjs_minor": payload["bpjs_minor"],
                "paid_minor": 0,
                "payment_status": "UNPAID",
                "finance_ref": f"FIN-{payload['payroll_run_id']}",
                "journal_entry_id": journal_entry_id,
            }
            _audit(
                connection,
                actor,
                f"payroll-accrual.post {payload['payroll_run_id']}",
                response,
                request_id,
            )
            idempotency.write(connection, key, payload_hash, 201, response)
            return 201, response
    except IntegrityError:
        with engine.connect() as connection:
            stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        raise ApiError(
            409, "PAYROLL_EXISTS", f"Payroll {payload['payroll_run_id']} sudah ada"
        ) from None


def get_payroll_accrual(run_id: str) -> dict[str, object]:
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT run_id, status, period, total_minor, gross_minor, pph21_minor,"
                " bpjs_minor, paid_minor, paid_pph21_minor, paid_bpjs_minor, journal_entry_id"
                " FROM payroll_accruals WHERE run_id = :run_id"
            ),
            {"run_id": run_id},
        ).first()
    if row is None:
        raise ApiError(404, "PAYROLL_NOT_FOUND", f"Payroll {run_id} tidak ada")
    return {
        "run_id": row.run_id,
        "status": row.status,
        "period": row.period,
        "total_minor": row.total_minor,
        "gross_minor": row.gross_minor,
        "pph21_minor": row.pph21_minor,
        "bpjs_minor": row.bpjs_minor,
        "paid_minor": row.paid_minor,
        "paid_pph21_minor": row.paid_pph21_minor,
        "paid_bpjs_minor": row.paid_bpjs_minor,
        "pph21_remaining_minor": row.pph21_minor - row.paid_pph21_minor,
        "bpjs_remaining_minor": row.bpjs_minor - row.paid_bpjs_minor,
        "payment_status": "PAID" if row.paid_minor >= row.total_minor else "UNPAID",
        "finance_ref": f"FIN-{row.run_id}",
        "journal_entry_id": row.journal_entry_id,
    }
