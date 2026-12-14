"""Seam HTTP payment maker-checker, callback CRM, dan antrean retry."""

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
        self.server.requests.append(
            {"method": self.command, "path": self.path, "headers": dict(self.headers), "body": body}
        )
        self.send_response(self.server.status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_PATCH = do_POST

    def log_message(self, format: str, *args) -> None:
        pass


@pytest.fixture
def crm(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    server.status = 200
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


def create_invoice(unit_price_minor: int = 10_000_000) -> dict:
    response = client.post(
        "/v1/invoices",
        json={
            "sales_order_id": "SO-PAY-1",
            "customer_id": "CUST-01",
            "invoice_date": "2026-11-19",
            "term_days": 30,
            "items": [
                {"description": "Komponen", "quantity": 1, "unit_price_minor": unit_price_minor}
            ],
        },
        headers={**bearer("crm-kel7"), "Idempotency-Key": "invoice:SO-PAY-1"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_payment(amount_minor: int = 11_100_000, headers: dict | None = None):
    return client.post(
        "/v1/payments",
        json={
            "reference_type": "INVOICE",
            "reference_id": "INV-SO-PAY-1",
            "paid_on": "2026-12-01",
            "amount_minor": amount_minor,
        },
        headers={**(headers or bearer("fin-demo")), "Idempotency-Key": "payment:INVOICE:INV-SO-PAY-1"},
    )


def approve(payment_id: int, checker: str = "fin-checker", key: str | None = None):
    return client.post(
        f"/v1/payments/{payment_id}/approve",
        headers={
            **bearer(checker),
            "Idempotency-Key": key or f"payment-approve:{payment_id}",
        },
    )


def scalar(query: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(query)).scalar_one()


def test_full_payment_approval_posts_journal_and_callback(crm) -> None:
    invoice = create_invoice()
    created = create_payment(invoice["total_minor"])

    assert created.status_code == 201, created.text
    payment = created.json()
    assert payment["status"] == "PENDING"
    assert payment["maker"] == "fin-demo"

    approved = approve(payment["payment_id"])

    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "PAID"
    assert body["checker"] == "fin-checker"
    assert body["invoice_status"] == "PAID"

    with engine.connect() as connection:
        status, paid = connection.execute(
            text("SELECT status, paid_minor FROM invoices")
        ).one()
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
    assert (status, paid) == ("PAID", invoice["total_minor"])
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Kas", invoice["total_minor"], 0),
        ("Piutang", 0, invoice["total_minor"]),
    ]

    assert len(crm.requests) == 2
    callback = crm.requests[0]
    assert callback["method"] == "POST"
    assert callback["path"] == "/api/v1/external/invoices/INV-SO-PAY-1/payment-callback"
    assert callback["headers"]["Idempotency-Key"] == f"invoice:SO-PAY-1:payment:{payment['payment_id']}"
    assert callback["body"]["status"] == "PAID"
    assert callback["body"]["paid_minor"] == invoice["total_minor"]
    assert callback["body"]["outstanding_minor"] == 0
    completion = crm.requests[1]
    assert completion["method"] == "PATCH"
    assert completion["path"] == "/sales-orders/SO-PAY-1/status"
    assert completion["headers"]["Idempotency-Key"] == "sales-order-status:SO-PAY-1:COMPLETED"
    assert completion["body"] == {"status": "COMPLETED"}
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT method, status, attempts FROM callback_attempts ORDER BY id")
        ).all()
    assert [(row.method, row.status, row.attempts) for row in rows] == [
        ("POST", "SENT", 1),
        ("PATCH", "SENT", 1),
    ]


def test_large_payment_requires_two_distinct_checkers(crm) -> None:
    # Hanya fin-demo dan fin-checker yang punya internal:write; tambah checker kedua
    # dengan hash dan scope yang sama agar approve kedua punya orang berbeda.
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO api_clients (client_id, secret_hash, scopes)"
                " SELECT 'fin-checker-2', secret_hash, scopes FROM api_clients"
                " WHERE client_id = 'fin-checker' ON CONFLICT (client_id) DO NOTHING"
            )
        )
    invoice = create_invoice(unit_price_minor=200_000_000)
    assert invoice["total_minor"] > 100_000_000
    payment_id = create_payment(invoice["total_minor"]).json()["payment_id"]
    journals_before = scalar("SELECT count(*) FROM journal_entries")

    first = approve(payment_id, checker="fin-checker", key=f"payment-approve:{payment_id}:1")
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "PENDING"
    assert body["checker"] == "fin-checker"
    assert body["approval_level"] == 1
    assert body["requires_second_approval"] is True
    assert body["first_checker"] == "fin-checker"
    assert body["first_approved_at"]
    # Tingkat pertama belum memposting jurnal pembayaran.
    assert scalar("SELECT count(*) FROM journal_entries") == journals_before
    assert scalar("SELECT status FROM payments") == "PENDING"

    same_checker = approve(
        payment_id, checker="fin-checker", key=f"payment-approve:{payment_id}:2"
    )
    assert same_checker.status_code == 422, same_checker.text
    assert same_checker.json()["error"]["code"] == "SELF_APPROVAL"
    assert scalar("SELECT count(*) FROM journal_entries") == journals_before

    second = approve(
        payment_id, checker="fin-checker-2", key=f"payment-approve:{payment_id}:3"
    )
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["status"] == "PAID"
    assert body["checker"] == "fin-checker-2"
    assert body["approval_level"] == 2
    assert body["requires_second_approval"] is False
    assert body["first_checker"] == "fin-checker"
    assert scalar("SELECT count(*) FROM journal_entries") == journals_before + 1


def test_payment_at_threshold_needs_one_checker(crm) -> None:
    # Tepat Rp100.000.000 masih cukup satu checker; dua checker hanya di atasnya.
    invoice = create_invoice(unit_price_minor=100_000_000)
    payment_id = create_payment(100_000_000).json()["payment_id"]

    approved = approve(payment_id, checker="fin-checker")

    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "PAID"
    assert approved.json()["approval_level"] == 1
    assert invoice["total_minor"] > 100_000_000


def test_partial_payment_maps_to_partial(crm) -> None:
    create_invoice()
    payment = create_payment(5_000_000).json()

    approved = approve(payment["payment_id"])

    assert approved.status_code == 200
    assert approved.json()["invoice_status"] == "PARTIALLY_PAID"
    assert crm.requests[0]["body"]["status"] == "PARTIAL"
    assert crm.requests[0]["body"]["outstanding_minor"] == 6_100_000
    assert scalar("SELECT status FROM invoices") == "PARTIALLY_PAID"


def test_maker_cannot_approve_own_payment() -> None:
    create_invoice()
    payment = create_payment(5_000_000).json()

    response = approve(payment["payment_id"], checker="fin-demo")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "SELF_APPROVAL"
    assert scalar("SELECT status FROM payments") == "PENDING"


def test_payment_replay_is_idempotent(crm) -> None:
    invoice = create_invoice()
    first = create_payment(invoice["total_minor"])
    second = create_payment(invoice["total_minor"])
    paid = approve(first.json()["payment_id"])
    replay = approve(first.json()["payment_id"])

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert paid.status_code == replay.status_code == 200
    assert paid.json() == replay.json()
    assert scalar("SELECT count(*) FROM payments") == 1
    assert scalar("SELECT count(*) FROM callback_attempts") == 2
    assert scalar("SELECT count(*) FROM journal_entries") == 2  # invoice + payment
    assert len(crm.requests) == 2


def test_payment_validates_reference_and_scope() -> None:
    create_invoice()
    overpay = create_payment(20_000_000)
    unknown = client.post(
        "/v1/payments",
        json={
            "reference_type": "INVOICE",
            "reference_id": "INV-TIDAK-ADA",
            "paid_on": "2026-12-01",
            "amount_minor": 1,
        },
        headers={**bearer("fin-demo"), "Idempotency-Key": "payment:INVOICE:INV-TIDAK-ADA"},
    )
    no_scope = create_payment(5_000_000, headers=bearer("crm-kel7"))

    assert overpay.status_code == 422
    assert overpay.json()["error"]["code"] == "PAYMENT_EXCEEDS_RECEIVABLE"
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "INVOICE_NOT_FOUND"
    assert no_scope.status_code == 403


def test_failed_callback_is_retried_with_same_key(crm) -> None:
    crm.status = 500
    invoice = create_invoice()
    payment = create_payment(invoice["total_minor"]).json()
    assert approve(payment["payment_id"]).status_code == 200

    assert scalar("SELECT count(*) FROM callback_attempts WHERE status = 'PENDING'") == 2
    assert scalar("SELECT attempts FROM callback_attempts ORDER BY id LIMIT 1") == 1
    assert scalar("SELECT last_error FROM callback_attempts ORDER BY id LIMIT 1") == "HTTP 500"

    crm.status = 200
    assert callbacks.retry_pending() == 2

    assert scalar("SELECT count(*) FROM callback_attempts WHERE status = 'SENT'") == 2
    assert scalar("SELECT attempts FROM callback_attempts ORDER BY id LIMIT 1") == 2
    assert len(crm.requests) == 4
    assert {request["headers"]["Idempotency-Key"] for request in crm.requests} == {
        f"invoice:SO-PAY-1:payment:{payment['payment_id']}",
        "sales-order-status:SO-PAY-1:COMPLETED",
    }
    assert crm.requests[0]["body"] == crm.requests[2]["body"]
    assert crm.requests[1]["body"] == crm.requests[3]["body"]


def test_callback_fails_closed_without_key(monkeypatch) -> None:
    monkeypatch.delenv("CRM_CLIENT_SECRET", raising=False)

    with pytest.raises(RuntimeError, match="CRM_CLIENT_SECRET"):
        callbacks._headers("CRM", "invoice:SO-1", "req-1")


def test_payment_survives_engine_restart(crm) -> None:
    create_invoice()
    payment = create_payment(5_000_000).json()
    first = approve(payment["payment_id"])
    engine.dispose()

    second = approve(payment["payment_id"])

    assert second.status_code == 200
    assert second.json() == first.json()
    assert scalar("SELECT count(*) FROM payments") == 1
    assert scalar("SELECT count(*) FROM journal_entries") == 2


def test_payment_obligations_and_history_include_all_reference_types(crm) -> None:
    invoice = create_invoice()
    payment = create_payment(5_000_000).json()
    duplicate = client.post(
        "/v1/payments",
        json={
            "reference_type": "INVOICE",
            "reference_id": "INV-SO-PAY-1",
            "paid_on": "2026-12-01",
            "amount_minor": 1_000_000,
        },
        headers={**bearer("fin-demo"), "Idempotency-Key": "payment:INVOICE:INV-SO-PAY-1:2"},
    )
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["error"]["code"] == "PAYMENT_PENDING_EXISTS"

    with engine.begin() as connection:
        vendor_journal = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES ('2026-11', DATE '2026-11-20', 'Seed vendor bill') RETURNING id"
            )
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO vendor_bills (bill_no, supplier_invoice_no, po_code, bill_date,"
                " subtotal_minor, tax_minor, payable_minor, paid_minor, status, journal_entry_id)"
                " VALUES ('VB-1', 'SI-1', 'PO-X', DATE '2026-11-20', 6_000_000, 1_000_000,"
                " 7_000_000, 0, 'MATCHED', :journal_id)"
            ),
            {"journal_id": vendor_journal},
        )
        payroll_journal = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES ('2026-11', DATE '2026-11-30', 'Seed payroll') RETURNING id"
            )
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO payroll_accruals (run_id, period, total_minor, gross_minor,"
                " paid_minor, pph21_minor, paid_pph21_minor, bpjs_minor, paid_bpjs_minor,"
                " status, journal_entry_id)"
                " VALUES ('RUN-X', '2026-11', 10_000_000, 12_000_000, 2_000_000,"
                " 1_000_000, 0, 500_000, 250_000, 'POSTED', :journal_id)"
            ),
            {"journal_id": payroll_journal},
        )

    obligations = client.get(
        "/v1/payment-obligations?status=all&per_page=100", headers=bearer("fin-demo")
    )
    assert obligations.status_code == 200, obligations.text
    by_reference = {
        (item["reference_type"], item["reference_id"]): item
        for item in obligations.json()["items"]
    }
    assert by_reference[("INVOICE", "INV-SO-PAY-1")]["outstanding_minor"] == invoice["total_minor"]
    assert by_reference[("INVOICE", "INV-SO-PAY-1")]["pending_payment"]["payment_id"] == payment[
        "payment_id"
    ]
    assert by_reference[("VENDOR_BILL", "VB-1")]["po_code"] == "PO-X"
    assert by_reference[("PAYROLL", "RUN-X")]["outstanding_minor"] == 8_000_000
    assert by_reference[("PAYROLL_PPH21", "RUN-X")]["outstanding_minor"] == 1_000_000
    assert by_reference[("PAYROLL_BPJS", "RUN-X")]["outstanding_minor"] == 250_000

    newest = client.get(
        "/v1/payment-obligations?status=all&sort=-due_date&per_page=100", headers=bearer("fin-demo")
    )
    assert newest.status_code == 200, newest.text
    dates = [
        item["due_date"] or item["bill_date"] or f"{item['period']}-01"
        for item in newest.json()["items"]
    ]
    assert dates == sorted(dates, reverse=True)
    assert len(dates) >= 5

    available = client.get(
        "/v1/payment-obligations?reference_type=INVOICE&status=available",
        headers=bearer("fin-demo"),
    )
    assert available.json()["total"] == 0

    assert approve(payment["payment_id"]).status_code == 200
    history = client.get(
        "/v1/payments?reference_type=INVOICE&reference_id=INV-SO-PAY-1&status=PAID",
        headers=bearer("fin-checker"),
    )
    assert history.status_code == 200, history.text
    assert history.json()["total"] == 1
    assert history.json()["items"][0]["maker"] == "fin-demo"
    assert history.json()["items"][0]["checker"] == "fin-checker"

    assert client.get("/v1/payment-obligations", headers=bearer("crm-kel7")).status_code == 403
    assert client.get("/v1/payments", headers=bearer("crm-kel7")).status_code == 403
    invalid = client.get(
        "/v1/payment-obligations?sort=nope", headers=bearer("fin-demo")
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "INVALID_SORT"
