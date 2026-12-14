"""Seam HTTP PO/GR, vendor bill, konsumsi, produksi, dan vendor debit note."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from features.order_to_cash import callbacks
from shared.db import engine

client = TestClient(app)
ITEMS = [{"item_code": "BRG-A", "qty": 1000, "unit_price_minor": 100_000}]


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/oauth/token":
            payload = json.dumps({"access_token": "scm-token", "expires_in": 3600}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.server.requests.append(
            {"path": self.path, "headers": dict(self.headers), "body": body}
        )
        self.send_response(self.server.status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args) -> None:
        pass


@pytest.fixture
def scm(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    server.status = 200
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("SCM_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("SCM_CLIENT_ID", "keuangan")
    monkeypatch.setenv("SCM_CLIENT_SECRET", "rahasia-scm")
    yield server
    server.shutdown()
    server.server_close()


def bearer(client_id: str = "scm-kel8") -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def post(path: str, body: dict, key: str, headers: dict | None = None):
    return client.post(
        path, json=body, headers={**(headers or bearer()), "Idempotency-Key": key}
    )


def make_po(po_code: str = "PO-BILL", cost_center: str = "CC-200", items: list | None = None):
    return post(
        "/v1/purchase-orders",
        {
            "po_code": po_code,
            "supplier_code": "SUP-001",
            "cost_center": cost_center,
            "period": "2026-11",
            "items": items or ITEMS,
            "currency": "IDR",
        },
        f"purchase-order:{po_code}",
    )


def make_gr(gr_code: str = "GR-BILL", po_code: str = "PO-BILL", ownership: str = "BUYER", items: list | None = None):
    return post(
        "/v1/goods-receipts",
        {
            "gr_code": gr_code,
            "po_code": po_code,
            "items": items or ITEMS,
            "ownership": ownership,
            "currency": "IDR",
        },
        f"goods-receipt:{gr_code}",
    )


def scalar(query: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(query)).scalar_one()


def test_purchase_order_reserves_budget_and_is_idempotent() -> None:
    first = make_po()
    second = make_po()
    duplicate = post(
        "/v1/purchase-orders",
        {
            "po_code": "PO-BILL",
            "supplier_code": "SUP-001",
            "cost_center": "CC-200",
            "period": "2026-11",
            "items": ITEMS,
            "currency": "IDR",
        },
        "purchase-order:PO-BILL:retry",
    )

    assert first.status_code == 201, first.text
    assert first.json()["total_minor"] == 100_000_000
    assert first.json()["remaining_minor"] == 100_000_000
    assert second.status_code == 201
    assert second.json() == first.json()
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "PO_EXISTS"
    assert scalar("SELECT count(*) FROM budget_reservations") == 1


def test_goods_receipt_validates_po() -> None:
    make_po()
    wrong = make_gr(items=[{"item_code": "BRG-A", "qty": 1000, "unit_price_minor": 99_000}])
    unknown = make_gr(gr_code="GR-UNKNOWN", po_code="PO-TIDAK-ADA")
    ok = make_gr()

    assert wrong.status_code == 422
    assert wrong.json()["error"]["code"] == "GOODS_RECEIPT_MISMATCH"
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "PO_NOT_FOUND"
    assert ok.status_code == 201
    assert ok.json()["status"] == "RECEIVED"


def test_vendor_bill_match_journal_callback_and_budget_release(scm) -> None:
    make_po()
    make_gr()

    response = post(
        "/v1/vendor-bills",
        {
            "supplier_invoice_no": "INV-SUP-1",
            "po_code": "PO-BILL",
            "gr_code": "GR-BILL",
            "bill_date": "2026-11-20",
            "items": ITEMS,
            "currency": "IDR",
        },
        "vendor-bill:INV-SUP-1",
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "MATCHED"
    assert (body["subtotal_minor"], body["ppn_minor"], body["payable_minor"]) == (
        100_000_000,
        11_000_000,
        111_000_000,
    )
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Persediaan", 100_000_000, 0),
        ("PPN Masukan", 11_000_000, 0),
        ("Utang Usaha", 0, 111_000_000),
    ]
    assert scalar("SELECT count(*) FROM budget_reservations WHERE released_at IS NOT NULL") == 1
    assert len(scm.requests) == 1
    assert scm.requests[0]["path"] == "/api/v1/external/vendor-bills/INV-SUP-1/status"
    assert scm.requests[0]["headers"]["Idempotency-Key"] == "vendor-bill:INV-SUP-1:created"
    assert scm.requests[0]["body"]["status"] == "UNPAID"


def test_vendor_bill_mismatch_and_consignment_rejected() -> None:
    make_po("PO-MISMATCH")
    make_gr("GR-MISMATCH", "PO-MISMATCH")
    mismatch = post(
        "/v1/vendor-bills",
        {
            "supplier_invoice_no": "INV-MISMATCH",
            "po_code": "PO-MISMATCH",
            "gr_code": "GR-MISMATCH",
            "bill_date": "2026-11-20",
            "items": [{"item_code": "BRG-A", "qty": 999, "unit_price_minor": 100_000}],
            "currency": "IDR",
        },
        "vendor-bill:INV-MISMATCH",
    )
    make_po("PO-CONSIGN")
    make_gr("GR-CONSIGN", "PO-CONSIGN", ownership="SUPPLIER")
    consignment = post(
        "/v1/vendor-bills",
        {
            "supplier_invoice_no": "INV-CONSIGN",
            "po_code": "PO-CONSIGN",
            "gr_code": "GR-CONSIGN",
            "bill_date": "2026-11-20",
            "items": ITEMS,
            "currency": "IDR",
        },
        "vendor-bill:INV-CONSIGN",
    )

    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "THREE_WAY_MATCH_FAILED"
    assert consignment.status_code == 422
    assert consignment.json()["error"]["code"] == "CONSIGNMENT_REQUIRES_CONSUMPTION"


def test_vendor_bill_rejects_non_idr_currency() -> None:
    response = post(
        "/v1/vendor-bills",
        {
            "supplier_invoice_no": "INV-USD",
            "po_code": "PO-USD",
            "gr_code": "GR-USD",
            "bill_date": "2026-11-20",
            "items": ITEMS,
            "currency": "USD",
        },
        "vendor-bill:INV-USD",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PAYLOAD_INVALID"


def test_material_consumption_posts_hpp_and_releases_budget() -> None:
    make_po("PO-CONSUME")
    make_gr("GR-CONSUME", "PO-CONSUME", ownership="SUPPLIER")
    response = post(
        "/v1/material-consumptions",
        {
            "consumption_id": "CONS-1",
            "po_code": "PO-CONSUME",
            "gr_code": "GR-CONSUME",
            "item_code": "BRG-A",
            "qty": 100,
            "unit_price_minor": 100_000,
            "consumption_date": "2026-11-21",
            "currency": "IDR",
        },
        "material-consumption:CONS-1",
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["amount_minor"], body["ppn_minor"], body["payable_minor"]) == (
        10_000_000,
        1_100_000,
        11_100_000,
    )
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("HPP", 10_000_000, 0),
        ("PPN Masukan", 1_100_000, 0),
        ("Utang Usaha", 0, 11_100_000),
    ]
    assert scalar("SELECT count(*) FROM budget_reservations WHERE released_at IS NOT NULL") == 1

    make_po("PO-BIASa")
    make_gr("GR-BIASa", "PO-BIASa", ownership="BUYER")
    rejected = post(
        "/v1/material-consumptions",
        {
            "consumption_id": "CONS-2",
            "po_code": "PO-BIASa",
            "gr_code": "GR-BIASa",
            "item_code": "BRG-A",
            "qty": 10,
            "unit_price_minor": 100_000,
            "consumption_date": "2026-11-21",
            "currency": "IDR",
        },
        "material-consumption:CONS-2",
    )
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "NOT_CONSIGNMENT"


def test_production_cost_records_once() -> None:
    first = post(
        "/v1/production-costs",
        {"order_code": "SO-HPP", "amount_minor": 62_000_000, "recorded_on": "2026-11-22", "currency": "IDR"},
        "production-cost:SO-HPP",
    )
    replay = post(
        "/v1/production-costs",
        {"order_code": "SO-HPP", "amount_minor": 62_000_000, "recorded_on": "2026-11-22", "currency": "IDR"},
        "production-cost:SO-HPP",
    )
    duplicate = post(
        "/v1/production-costs",
        {"order_code": "SO-HPP", "amount_minor": 62_000_000, "recorded_on": "2026-11-22", "currency": "IDR"},
        "production-cost:SO-HPP:retry",
    )

    assert first.status_code == 201
    assert replay.json() == first.json()
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "PRODUCTION_COST_EXISTS"


def test_vendor_debit_note_requires_credit_note_and_calls_scm(scm) -> None:
    rejected = post(
        "/v1/vendor-debit-notes",
        {"complaint_id": "CMP-2026-006", "supplier_code": "SUP-001", "lot_no": "LOT-1", "issued_on": "2026-11-25"},
        "vendor-debit-note:CMP-2026-006",
        headers=bearer("fin-demo"),
    )
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "COMPLAINT_NOT_APPROVED"

    invoice = client.post(
        "/v1/invoices",
        json={
            "sales_order_id": "SO-VDN",
            "customer_id": "CUST-VDN",
            "invoice_date": "2026-11-19",
            "term_days": 30,
            "items": [{"description": "Komponen", "quantity": 1, "unit_price_minor": 10_000_000}],
        },
        headers={**bearer("crm-kel7"), "Idempotency-Key": "invoice:SO-VDN"},
    )
    assert invoice.status_code == 201
    note = client.post(
        "/v1/credit-notes",
        json={"complaint_id": "CMP-2026-006", "invoice_no": "INV-SO-VDN", "issued_on": "2026-11-25", "amount_minor": 2_250_000},
        headers={**bearer("crm-kel7"), "Idempotency-Key": "credit-note:CMP-2026-006"},
    )
    assert note.status_code == 201

    first = post(
        "/v1/vendor-debit-notes",
        {"complaint_id": "CMP-2026-006", "supplier_code": "SUP-001", "lot_no": "LOT-1", "issued_on": "2026-11-25"},
        "vendor-debit-note:CMP-2026-006",
        headers=bearer("fin-demo"),
    )
    replay = post(
        "/v1/vendor-debit-notes",
        {"complaint_id": "CMP-2026-006", "supplier_code": "SUP-001", "lot_no": "LOT-1", "issued_on": "2026-11-25"},
        "vendor-debit-note:CMP-2026-006",
        headers=bearer("fin-demo"),
    )

    assert first.status_code == 201, first.text
    assert first.json()["debit_note_no"] == "VDN-006"
    assert first.json()["amount_minor"] == note.json()["total_minor"]
    assert replay.json() == first.json()
    assert len(scm.requests) == 1
    assert scm.requests[0]["path"] == "/api/v1/external/vendor-debit-notes/VDN-006"
    assert scm.requests[0]["headers"]["Idempotency-Key"] == "vendor-debit-note:CMP-2026-006"
    assert scm.requests[0]["body"]["lot_no"] == "LOT-1"
    assert scm.requests[0]["body"]["amount_minor"] == note.json()["total_minor"]


def test_vendor_bill_payment_callback_paid(scm) -> None:
    make_po("PO-PAY")
    make_gr("GR-PAY", "PO-PAY")
    bill = post(
        "/v1/vendor-bills",
        {
            "supplier_invoice_no": "INV-PAY",
            "po_code": "PO-PAY",
            "gr_code": "GR-PAY",
            "bill_date": "2026-11-20",
            "items": ITEMS,
            "currency": "IDR",
        },
        "vendor-bill:INV-PAY",
    ).json()

    payment = client.post(
        "/v1/payments",
        json={
            "reference_type": "VENDOR_BILL",
            "reference_id": "INV-PAY",
            "paid_on": "2026-12-01",
            "amount_minor": bill["payable_minor"],
        },
        headers={**bearer("fin-demo"), "Idempotency-Key": "payment:VENDOR_BILL:INV-PAY"},
    )
    assert payment.status_code == 201, payment.text
    approved = client.post(
        f"/v1/payments/{payment.json()['payment_id']}/approve",
        headers={
            **bearer("fin-checker"),
            "Idempotency-Key": f"payment-approve:{payment.json()['payment_id']}",
        },
    )

    # Tagihan Rp111.000.000 > Rp100.000.000: checker pertama baru 1/2.
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "PENDING"
    assert approved.json()["requires_second_approval"] is True
    approved = client.post(
        f"/v1/payments/{payment.json()['payment_id']}/approve",
        headers={
            **bearer("fin-manager"),
            "Idempotency-Key": f"payment-approve:{payment.json()['payment_id']}:2",
        },
    )

    assert approved.status_code == 200, approved.text
    assert approved.json()["reference_status"] == "PAID"
    assert scalar("SELECT status FROM vendor_bills") == "PAID"
    assert [r["body"]["status"] for r in scm.requests] == ["UNPAID", "PAID"]
    assert scm.requests[1]["headers"]["Idempotency-Key"] == f"vendor-bill:INV-PAY:payment:{payment.json()['payment_id']}"
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": approved.json()["journal_entry_id"]},
        ).all()
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Utang Usaha", bill["payable_minor"], 0),
        ("Kas", 0, bill["payable_minor"]),
    ]


def test_vendor_bill_payment_must_be_full(scm) -> None:
    make_po("PO-PART")
    make_gr("GR-PART", "PO-PART")
    bill = post(
        "/v1/vendor-bills",
        {
            "supplier_invoice_no": "INV-PART",
            "po_code": "PO-PART",
            "gr_code": "GR-PART",
            "bill_date": "2026-11-20",
            "items": ITEMS,
            "currency": "IDR",
        },
        "vendor-bill:INV-PART",
    ).json()

    partial = client.post(
        "/v1/payments",
        json={
            "reference_type": "VENDOR_BILL",
            "reference_id": "INV-PART",
            "paid_on": "2026-12-01",
            "amount_minor": bill["payable_minor"] // 2,
        },
        headers={**bearer("fin-demo"), "Idempotency-Key": "payment:VENDOR_BILL:INV-PART"},
    )

    assert partial.status_code == 422
    assert partial.json()["error"]["code"] == "PAYMENT_PARTIAL_UNSUPPORTED"

    full = client.post(
        "/v1/payments",
        json={
            "reference_type": "VENDOR_BILL",
            "reference_id": "INV-PART",
            "paid_on": "2026-12-01",
            "amount_minor": bill["payable_minor"],
        },
        headers={**bearer("fin-demo"), "Idempotency-Key": "payment:VENDOR_BILL:INV-PART"},
    )
    assert full.status_code == 201, full.text

def test_vendor_bill_full_payment_refused_when_bill_balance_moved(scm) -> None:
    make_po("PO-MOVE")
    make_gr("GR-MOVE", "PO-MOVE")
    bill = post(
        "/v1/vendor-bills",
        {
            "supplier_invoice_no": "INV-MOVE",
            "po_code": "PO-MOVE",
            "gr_code": "GR-MOVE",
            "bill_date": "2026-11-20",
            "items": ITEMS,
            "currency": "IDR",
        },
        "vendor-bill:INV-MOVE",
    ).json()
    full = client.post(
        "/v1/payments",
        json={
            "reference_type": "VENDOR_BILL",
            "reference_id": "INV-MOVE",
            "paid_on": "2026-12-01",
            "amount_minor": bill["payable_minor"],
        },
        headers={**bearer("fin-demo"), "Idempotency-Key": "payment:VENDOR_BILL:INV-MOVE"},
    )
    assert full.status_code == 201, full.text
    # Bayar penuh saat create cukup; approve tetap menolak bila sisa bill berubah sesudahnya
    # (penolakan create parsial = test_vendor_bill_payment_must_be_full).
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE vendor_bills SET paid_minor = paid_minor + 1 WHERE bill_no = 'INV-MOVE'")
        )
    stale = client.post(
        f"/v1/payments/{full.json()['payment_id']}/approve",
        headers={
            **bearer("fin-checker"),
            "Idempotency-Key": f"payment-approve:{full.json()['payment_id']}",
        },
    )
    # Tagihan Rp111.000.000 > Rp100.000.000: checker pertama hanya mencatat 1/2;
    # validasi sisa tagihan terjadi saat checker kedua memposting.
    assert stale.status_code == 200, stale.text
    assert stale.json()["status"] == "PENDING"
    stale = client.post(
        f"/v1/payments/{full.json()['payment_id']}/approve",
        headers={
            **bearer("fin-manager"),
            "Idempotency-Key": f"payment-approve:{full.json()['payment_id']}:2",
        },
    )
    # OVERDRAW karena pembayaran > sisa, atau PARTIAL_UNSUPPORTED karena berhenti sesudah bayar
    # penuh bukan lagi pembayaran penuh. Keduanya 422; yang wajib dijamin: tidak ada jurnal.
    assert stale.status_code == 422
    assert stale.json()["error"]["code"] in {"PAYMENT_PARTIAL_UNSUPPORTED", "PAYMENT_EXCEEDS_RECEIVABLE"}
    assert scalar("SELECT status FROM vendor_bills") == "MATCHED"


def test_vendor_bill_survives_engine_restart() -> None:
    make_po("PO-RESTART")
    make_gr("GR-RESTART", "PO-RESTART")
    body = {
        "supplier_invoice_no": "INV-RESTART",
        "po_code": "PO-RESTART",
        "gr_code": "GR-RESTART",
        "bill_date": "2026-11-20",
        "items": ITEMS,
        "currency": "IDR",
    }
    first = post("/v1/vendor-bills", body, "vendor-bill:INV-RESTART")
    engine.dispose()
    second = post("/v1/vendor-bills", body, "vendor-bill:INV-RESTART")

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert scalar("SELECT count(*) FROM vendor_bills") == 1
    assert scalar("SELECT count(*) FROM journal_entries") == 1


def test_vendor_debit_note_callback_retry(scm) -> None:
    invoice = client.post(
        "/v1/invoices",
        json={
            "sales_order_id": "SO-VDN-RETRY",
            "customer_id": "CUST-VDN",
            "invoice_date": "2026-11-19",
            "term_days": 30,
            "items": [{"description": "Komponen", "quantity": 1, "unit_price_minor": 10_000_000}],
        },
        headers={**bearer("crm-kel7"), "Idempotency-Key": "invoice:SO-VDN-RETRY"},
    )
    assert invoice.status_code == 201
    note = client.post(
        "/v1/credit-notes",
        json={
            "complaint_id": "CMP-RETRY",
            "invoice_no": "INV-SO-VDN-RETRY",
            "issued_on": "2026-11-25",
            "amount_minor": 2_250_000,
        },
        headers={**bearer("crm-kel7"), "Idempotency-Key": "credit-note:CMP-RETRY"},
    )
    assert note.status_code == 201

    scm.status = 500
    created = post(
        "/v1/vendor-debit-notes",
        {"complaint_id": "CMP-RETRY", "supplier_code": "SUP-001", "lot_no": "LOT-R", "issued_on": "2026-11-25"},
        "vendor-debit-note:CMP-RETRY",
        headers=bearer("fin-demo"),
    )
    assert created.status_code == 201
    assert scalar("SELECT status FROM callback_attempts") == "PENDING"

    scm.status = 200
    assert callbacks.retry_pending() == 1
    assert scalar("SELECT status FROM callback_attempts") == "SENT"
    assert len(scm.requests) == 2
    assert {r["headers"]["Idempotency-Key"] for r in scm.requests} == {"vendor-debit-note:CMP-RETRY"}


def test_replayed_purchase_order_restores_missing_mirror() -> None:
    """Cermin lama sempat hanya di memori: setelah restart vendor bill gagal 404.
    Kiriman ulang PO/GR dengan key asli harus memulihkan cermin, bukan hanya memutar respons."""
    make_po("PO-REHYDRATE")
    make_gr("GR-REHYDRATE", "PO-REHYDRATE")
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM scm_goods_receipts"))
        connection.execute(text("DELETE FROM scm_purchase_orders"))

    assert post(
        "/v1/purchase-orders",
        {"po_code": "PO-REHYDRATE", "supplier_code": "SUP-001", "cost_center": "CC-200",
         "period": "2026-11", "items": ITEMS, "currency": "IDR"},
        "purchase-order:PO-REHYDRATE",
    ).status_code == 201
    assert post(
        "/v1/goods-receipts",
        {"gr_code": "GR-REHYDRATE", "po_code": "PO-REHYDRATE", "items": ITEMS,
         "ownership": "BUYER", "currency": "IDR"},
        "goods-receipt:GR-REHYDRATE",
    ).status_code == 201

    bill = post(
        "/v1/vendor-bills",
        {"supplier_invoice_no": "INV-REHYDRATE", "po_code": "PO-REHYDRATE",
         "gr_code": "GR-REHYDRATE", "bill_date": "2026-11-20", "items": ITEMS, "currency": "IDR"},
        "vendor-bill:INV-REHYDRATE",
    )
    assert bill.status_code == 201, bill.text
    assert scalar("SELECT count(*) FROM scm_purchase_orders") == 1
