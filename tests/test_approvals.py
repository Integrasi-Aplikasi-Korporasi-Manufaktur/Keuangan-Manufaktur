"""Seam HTTP persetujuan manual: antrean 202, setujui, tolak, idempotensi, callback pemohon."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from shared.db import engine

client = TestClient(app)
INVOICE = {
    "sales_order_id": "SO-APR-1",
    "customer_id": "CUST-01",
    "invoice_date": "2026-11-29",
    "term_days": 30,
    "items": [{"description": "Bracket", "quantity": 2, "unit_price_minor": 5_000_000}],
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/oauth/token":
            payload = json.dumps({"access_token": "crm-token", "expires_in": 3600}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.server.requests.append({"method": self.command, "path": self.path, "body": body})
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_PATCH = do_POST

    def log_message(self, format: str, *args) -> None:
        pass


@pytest.fixture
def crm(monkeypatch):
    monkeypatch.setenv("MANUAL_APPROVAL_KINDS", "ALL")
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("CRM_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("CRM_CLIENT_ID", "keuangan")
    monkeypatch.setenv("CRM_CLIENT_SECRET", "rahasia-crm")
    yield server
    server.shutdown()
    server.server_close()


def bearer(client_id: str) -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def request_invoice(body: dict | None = None, key: str = "invoice:SO-APR-1"):
    return client.post(
        "/v1/invoices",
        json=body or INVOICE,
        headers={**bearer("crm-kel7"), "Idempotency-Key": key},
    )


def scalar(query: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(query)).scalar_one()


def test_gated_invoice_waits_then_posts_on_approve(crm) -> None:
    pending = request_invoice()
    assert pending.status_code == 202, pending.text
    body = pending.json()
    assert body["status"] == "PENDING"
    assert body["kind"] == "INVOICE"
    assert body["reference"] == "SO-APR-1"
    assert body["amount_minor"] == 11_100_000
    assert body["status_url"] == f"/v1/approvals/{body['approval_id']}"
    assert scalar("SELECT count(*) FROM invoices") == 0
    assert scalar("SELECT count(*) FROM journal_entries") == 0

    # Kirim ulang selama menunggu: jawaban sama, tidak membuat antrean kedua.
    again = request_invoice()
    assert again.status_code == 202
    assert again.json()["approval_id"] == body["approval_id"]
    assert scalar("SELECT count(*) FROM approval_requests") == 1

    listed = client.get("/v1/approvals?status=PENDING", headers=bearer("fin-demo")).json()
    assert listed["counts"]["PENDING"] == 1
    assert listed["items"][0]["request"]["sales_order_id"] == "SO-APR-1"

    approved = client.post(f"/v1/approvals/{body['approval_id']}/approve", headers=bearer("fin-demo"))
    assert approved.status_code == 200, approved.text
    decision = approved.json()
    assert decision["status"] == "APPROVED"
    assert decision["decided_by"] == "fin-demo"
    assert decision["result"]["invoice_no"] == "INV-SO-APR-1"
    assert scalar("SELECT count(*) FROM invoices") == 1
    # Jurnal baru lahir saat approve, bukan saat permintaan masuk (202 di atas).
    assert scalar("SELECT count(*) FROM journal_entries") == 1
    entry_id = scalar("SELECT journal_entry_id FROM invoices")
    with engine.connect() as connection:
        lines = {
            row.account: (row.debit_minor, row.credit_minor)
            for row in connection.execute(
                text(
                    "SELECT account, debit_minor, credit_minor FROM journal_lines"
                    " WHERE entry_id = :id"
                ),
                {"id": entry_id},
            )
        }
    assert lines == {
        "Piutang": (11_100_000, 0),
        "Pendapatan": (0, 10_000_000),
        "PPN Keluar": (0, 1_100_000),
    }
    # Invoice tetap atas nama pemohon CRM, persetujuan atas nama Keuangan.
    assert scalar("SELECT count(*) FROM audit_events WHERE who = 'crm-kel7' AND what LIKE 'invoice.post%'") == 1
    assert scalar("SELECT count(*) FROM audit_events WHERE who = 'fin-demo' AND what LIKE 'approval.approve%'") == 1

    paths = [request["path"] for request in crm.requests]
    assert f"/api/v1/external/approvals/{body['approval_id']}" in paths
    callback = next(r for r in crm.requests if r["path"].startswith("/api/v1/external/approvals/"))
    assert callback["body"]["status"] == "APPROVED"
    assert callback["body"]["result"]["invoice_no"] == "INV-SO-APR-1"

    # Setelah disetujui, kiriman ulang mendapat dokumen final.
    replay = request_invoice()
    assert replay.status_code == 201
    assert replay.json()["invoice_no"] == "INV-SO-APR-1"

    polled = client.get(f"/v1/approvals/{body['approval_id']}", headers=bearer("crm-kel7"))
    assert polled.json()["status"] == "APPROVED"

    twice = client.post(f"/v1/approvals/{body['approval_id']}/approve", headers=bearer("fin-demo"))
    assert twice.status_code == 409
    assert twice.json()["error"]["code"] == "APPROVAL_NOT_PENDING"


def test_reject_records_reason_and_notifies_requester(crm) -> None:
    approval_id = request_invoice().json()["approval_id"]

    short = client.post(
        f"/v1/approvals/{approval_id}/reject", json={"reason": "x"}, headers=bearer("fin-demo")
    )
    assert short.status_code == 400

    rejected = client.post(
        f"/v1/approvals/{approval_id}/reject",
        json={"reason": "Harga tidak sesuai kontrak"},
        headers=bearer("fin-demo"),
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED"
    assert scalar("SELECT count(*) FROM invoices") == 0

    callback = crm.requests[-1]
    assert callback["path"] == f"/api/v1/external/approvals/{approval_id}"
    assert callback["body"]["status"] == "REJECTED"
    assert callback["body"]["reason"] == "Harga tidak sesuai kontrak"

    # Sesudah REJECTED, kirim ulang membuat attempt baru (202), bukan 422.
    replay = request_invoice()
    assert replay.status_code == 202, replay.text
    assert replay.json()["status"] == "PENDING"
    assert replay.json()["approval_id"] != approval_id


def test_resubmit_after_reject_creates_new_attempt(crm) -> None:
    first_id = request_invoice().json()["approval_id"]
    rejected = client.post(
        f"/v1/approvals/{first_id}/reject",
        json={"reason": "Harga tidak sesuai kontrak"},
        headers=bearer("fin-demo"),
    )
    assert rejected.status_code == 200, rejected.text
    journals_before = scalar("SELECT count(*) FROM journal_entries")

    # Key dan payload sama sesudah REJECTED: attempt baru 202.
    second = request_invoice()
    assert second.status_code == 202, second.text
    second_id = second.json()["approval_id"]
    assert second_id != first_id
    assert second.json()["status"] == "PENDING"
    assert scalar("SELECT count(*) FROM approval_requests") == 2

    rejected_second = client.post(
        f"/v1/approvals/{second_id}/reject",
        json={"reason": "Harga tidak sesuai kontrak"},
        headers=bearer("fin-demo"),
    )
    assert rejected_second.status_code == 200, rejected_second.text

    # Amount berbeda sesudah REJECTED juga 202, bukan 409.
    changed = {
        **INVOICE,
        "items": [{"description": "Bracket", "quantity": 2, "unit_price_minor": 6_000_000}],
    }
    third = request_invoice(changed)
    assert third.status_code == 202, third.text
    third_id = third.json()["approval_id"]
    assert third_id != second_id
    assert third.json()["status"] == "PENDING"
    assert third.json()["amount_minor"] == 13_320_000

    approved = client.post(f"/v1/approvals/{third_id}/approve", headers=bearer("fin-demo"))
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert scalar("SELECT count(*) FROM journal_entries") == journals_before + 1


def test_conflicting_payload_and_scope(crm) -> None:
    request_invoice()
    changed = {**INVOICE, "term_days": 45}
    conflict = request_invoice(changed)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    approval_id = scalar("SELECT id FROM approval_requests")
    forbidden = client.post(f"/v1/approvals/{approval_id}/approve", headers=bearer("crm-kel7"))
    assert forbidden.status_code == 403

    missing = client.post("/v1/approvals/999/approve", headers=bearer("fin-demo"))
    assert missing.status_code == 404


def test_business_error_on_approve_keeps_request_pending(crm) -> None:
    first = request_invoice(key="invoice:SO-APR-1:a").json()["approval_id"]
    second = request_invoice(key="invoice:SO-APR-1:b").json()["approval_id"]
    assert client.post(f"/v1/approvals/{first}/approve", headers=bearer("fin-demo")).status_code == 200

    duplicate = client.post(f"/v1/approvals/{second}/approve", headers=bearer("fin-demo"))
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "INVOICE_EXISTS"
    assert client.get(f"/v1/approvals/{second}", headers=bearer("fin-demo")).json()["status"] == "PENDING"


def test_vendor_debit_note_without_credit_note_rejected_before_queue(monkeypatch) -> None:
    monkeypatch.setenv("MANUAL_APPROVAL_KINDS", "VENDOR_DEBIT_NOTE")
    body = {
        "complaint_id": "CMP-APR-VDN",
        "supplier_code": "SUP-001",
        "lot_no": "LOT-APR-VDN",
        "issued_on": "2026-11-25",
        "currency": "IDR",
    }
    url = "/v1/vendor-debit-notes"
    headers = {**bearer("scm-kel8"), "Idempotency-Key": "vendor-debit-note:CMP-APR-VDN"}

    rejected = client.post(url, json=body, headers=headers)
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "COMPLAINT_NOT_APPROVED"
    assert scalar("SELECT count(*) FROM approval_requests") == 0

    invoice = client.post(
        "/v1/invoices",
        json={**INVOICE, "sales_order_id": "SO-APR-VDN"},
        headers={**bearer("crm-kel7"), "Idempotency-Key": "invoice:SO-APR-VDN"},
    )
    assert invoice.status_code == 201, invoice.text
    note = client.post(
        "/v1/credit-notes",
        json={
            "complaint_id": "CMP-APR-VDN",
            "invoice_no": invoice.json()["invoice_no"],
            "issued_on": "2026-11-25",
            "amount_minor": 1_000_000,
        },
        headers={**bearer("crm-kel7"), "Idempotency-Key": "credit-note:CMP-APR-VDN"},
    )
    assert note.status_code == 201, note.text

    queued = client.post(url, json=body, headers=headers)
    assert queued.status_code == 202, queued.text
    assert queued.json()["amount_minor"] == note.json()["total_minor"]
    assert scalar("SELECT count(*) FROM approval_requests WHERE kind = 'VENDOR_DEBIT_NOTE'") == 1


def test_switch_off_posts_directly(monkeypatch) -> None:
    monkeypatch.setenv("MANUAL_APPROVAL_KINDS", "VENDOR_BILL")
    direct = request_invoice()
    assert direct.status_code == 201
    assert scalar("SELECT count(*) FROM approval_requests") == 0


def test_budget_reservation_is_gated(monkeypatch) -> None:
    monkeypatch.setenv("MANUAL_APPROVAL_KINDS", "BUDGET_RESERVATION")
    response = client.post(
        "/v1/budget-reservations",
        json={
            "manpower_request_id": "MR-APR-1",
            "cost_center": "WH-01",
            "period": "2026-11",
            "headcount": 2,
            "estimated_salary_minor": 1_000_000,
        },
        headers={**bearer("hrm-kel12"), "Idempotency-Key": "budget-reservation:MR-APR-1"},
    )
    assert response.status_code == 202, response.text
    approval_id = response.json()["approval_id"]
    assert scalar("SELECT count(*) FROM budget_reservations WHERE external_ref = 'MR-APR-1'") == 0

    approved = client.post(f"/v1/approvals/{approval_id}/approve", headers=bearer("fin-demo"))
    assert approved.status_code == 200, approved.text
    assert approved.json()["result"]["kind"] == "SALARY"
    assert scalar("SELECT count(*) FROM budget_reservations WHERE external_ref = 'MR-APR-1'") == 1


def test_gated_production_cost_records_without_journal(monkeypatch) -> None:
    # PRODUCTION_COST memang tidak berjurnal: tabelnya tanpa journal_entry_id dan
    # kontrak tidak menjanjikan jurnal. Approval hanya mencatat biaya produksi;
    # jurnal HPP lahir dari konsumsi material.
    monkeypatch.setenv("MANUAL_APPROVAL_KINDS", "PRODUCTION_COST")
    response = client.post(
        "/v1/production-costs",
        json={
            "order_code": "SO-APR-PC",
            "amount_minor": 62_000_000,
            "recorded_on": "2026-11-22",
            "currency": "IDR",
        },
        headers={**bearer("scm-kel8"), "Idempotency-Key": "production-cost:SO-APR-PC"},
    )
    assert response.status_code == 202, response.text
    approval_id = response.json()["approval_id"]
    assert scalar("SELECT count(*) FROM production_costs") == 0
    assert scalar("SELECT count(*) FROM journal_entries") == 0

    approved = client.post(f"/v1/approvals/{approval_id}/approve", headers=bearer("fin-demo"))
    assert approved.status_code == 200, approved.text
    assert approved.json()["result"]["status"] == "RECORDED"
    assert scalar("SELECT count(*) FROM production_costs") == 1
    assert scalar("SELECT count(*) FROM journal_entries") == 0


def test_purchase_order_item_name_shown_in_request(monkeypatch) -> None:
    # SCM boleh mengirim item_name agar rincian Persetujuan menampilkan nama bahan, bukan hanya kode.
    monkeypatch.setenv("MANUAL_APPROVAL_KINDS", "PURCHASE_ORDER")
    body = {
        "po_code": "PO-APR-NAME",
        "supplier_code": "SUP-001",
        "cost_center": "CC-200",
        "period": "2026-11",
        "items": [
            {"item_code": "MAT-003", "item_name": "Rumah filter", "qty": 10, "unit_price_minor": 18_000},
            {"item_code": "MAT-009", "qty": 5, "unit_price_minor": 22_000},
        ],
        "currency": "IDR",
    }
    response = client.post(
        "/v1/purchase-orders",
        json=body,
        headers={**bearer("scm-kel8"), "Idempotency-Key": "purchase-order:PO-APR-NAME"},
    )
    assert response.status_code == 202, response.text
    approval_id = response.json()["approval_id"]

    pending = client.get("/v1/approvals?status=PENDING", headers=bearer("fin-demo"))
    assert pending.status_code == 200, pending.text
    request = next(item for item in pending.json()["items"] if item["approval_id"] == approval_id)["request"]
    assert request["items"][0]["item_name"] == "Rumah filter"
    # Baris tanpa nama tidak diberi item_name null, jadi payload lama tetap sama persis.
    assert "item_name" not in request["items"][1]

    approved = client.post(f"/v1/approvals/{approval_id}/approve", headers=bearer("fin-demo"))
    assert approved.status_code == 200, approved.text
    assert scalar("SELECT count(*) FROM scm_purchase_orders WHERE po_code = 'PO-APR-NAME'") == 1
