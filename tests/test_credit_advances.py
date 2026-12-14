"""Seam HTTP cek kredit dan CustomerAdvance."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from shared.db import engine

client = TestClient(app)
INVOICE = {
    "sales_order_id": "SO-INV-1",
    "customer_id": "CUST-01",
    "invoice_date": "2026-11-29",
    "term_days": 30,
    "items": [{"description": "Bracket", "quantity": 2, "unit_price_minor": 5_000_000}],
}
ADVANCE = {
    "sales_order_id": "SO-DP-1",
    "customer_id": "CUST-01",
    "received_on": "2026-11-29",
    "amount_minor": 5_000_000,
}


def bearer(client_id: str = "crm-kel7") -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def advance(headers: dict[str, str] | None = None, body: dict | None = None, key: str = "customer-advance:SO-DP-1"):
    return client.post(
        "/v1/customer-advances",
        json=body or ADVANCE,
        headers={**(headers or bearer()), "Idempotency-Key": key},
    )


def create_invoice(body: dict | None = None, key: str = "invoice:SO-INV-1"):
    return client.post(
        "/v1/invoices",
        json=body or INVOICE,
        headers={**bearer(), "Idempotency-Key": key},
    )


def check(limit: int = 50_000_000, order: int = 20_000_000) -> dict:
    response = client.post(
        "/v1/credit-checks",
        json={
            "sales_order_id": "SO-CHECK-1",
            "customer_id": "CUST-01",
            "credit_limit_minor": limit,
            "order_amount_minor": order,
        },
        headers=bearer(),
    )
    assert response.status_code == 200, response.text
    return response.json()


def scalar(query: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(query)).scalar_one()


def test_credit_check_uses_unpaid_invoices_and_advances() -> None:
    assert create_invoice().status_code == 201
    assert advance().status_code == 201

    body = check()

    assert body["unpaid_invoices_minor"] == 11_100_000
    assert body["advance_available_minor"] == 5_000_000
    assert body["exposure_minor"] == 26_100_000
    assert body["remaining_limit_minor"] == 23_900_000
    assert body["decision"] == "APPROVED"
    assert "dalam limit" in body["reason"]


def test_credit_check_rejects_over_limit() -> None:
    body = check(limit=10_000_000, order=20_000_000)

    assert body["decision"] == "REJECTED"
    assert body["exposure_minor"] == 20_000_000
    assert body["remaining_limit_minor"] == -10_000_000
    assert "melebihi limit" in body["reason"]


def test_advance_rejects_invoice_of_other_customer() -> None:
    issued = create_invoice(body={**INVOICE, "customer_id": "CUST-02"})
    assert issued.status_code == 201, issued.text

    # customer-advance:SO-INV-1 sudah terpakai di test lain; payload beda memang 409, jadi
    # pakai key lain agar cek customer invoice yang diuji, bukan konflik idempotensi.
    response = advance(
        body={**ADVANCE, "sales_order_id": "SO-INV-1", "customer_id": "CUST-01"},
        key="customer-advance:SO-INV-1:mismatch",
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "ADVANCE_CUSTOMER_MISMATCH"
    assert scalar("SELECT count(*) FROM customer_advances") == 0


def test_advance_posts_liability_journal_and_audit() -> None:
    response = advance(
        headers={**bearer(), "X-Request-ID": "req-advance-1"},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "OPEN"
    assert body["currency"] == "IDR"
    assert body["amount_minor"] == body["remaining_minor"] == 5_000_000

    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
        audit = connection.execute(
            text("SELECT who, after_json, request_id FROM audit_events")
        ).one()

    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Kas", 5_000_000, 0),
        ("CustomerAdvance", 0, 5_000_000),
    ]
    assert audit.who == "crm-kel7"
    assert audit.request_id == "req-advance-1"
    assert json.loads(audit.after_json)["advance_id"] == body["advance_id"]
    assert "Bearer" not in audit.after_json


def test_advance_replays_without_new_rows() -> None:
    first = advance()
    second = advance()

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert scalar("SELECT count(*) FROM customer_advances") == 1
    assert scalar("SELECT count(*) FROM journal_entries") == 1
    assert scalar("SELECT count(*) FROM audit_events") == 1


def test_advance_conflicts_are_409() -> None:
    advance()
    changed = {**ADVANCE, "amount_minor": 6_000_000}

    same_key = advance(body=changed)
    new_key = advance(key="customer-advance:SO-DP-1:retry")

    assert same_key.status_code == 409
    assert same_key.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    message = same_key.json()["error"]["message"]
    assert "tersimpan CUST-01/5000000/2026-11-29" in message
    assert "diterima CUST-01/6000000/2026-11-29" in message
    assert new_key.status_code == 409
    assert new_key.json()["error"]["code"] == "ADVANCE_EXISTS"


def test_advance_validates_payload_and_scope() -> None:
    no_key = client.post("/v1/customer-advances", json=ADVANCE, headers=bearer())
    no_scope = advance(headers=bearer("scm-kel8"))
    zero = advance(body={**ADVANCE, "amount_minor": 0})

    assert no_key.status_code == 400
    assert no_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert no_scope.status_code == 403
    assert no_scope.json()["error"]["code"] == "FORBIDDEN"
    assert zero.status_code == 400
    assert zero.json()["error"]["code"] == "PAYLOAD_INVALID"


def test_advance_survives_engine_restart() -> None:
    first = advance()
    engine.dispose()

    second = advance()

    assert second.status_code == 201
    assert second.json() == first.json()
    assert scalar("SELECT count(*) FROM customer_advances") == 1


def test_invoice_applies_existing_advance() -> None:
    assert advance().status_code == 201
    response = create_invoice(
        {**INVOICE, "sales_order_id": "SO-DP-1"},
        key="invoice:SO-DP-1",
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "PARTIALLY_PAID"
    assert body["advance_applied_minor"] == 5_000_000
    assert body["receivable_minor"] == 6_100_000
    assert body["total_minor"] == 11_100_000

    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
        callback = connection.execute(
            text("SELECT target, status, payload_json FROM callback_attempts")
        ).one()
        advance_row = connection.execute(
            text("SELECT remaining_minor, status FROM customer_advances")
        ).one()

    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Piutang", 6_100_000, 0),
        ("Pendapatan", 0, 10_000_000),
        ("PPN Keluar", 0, 1_100_000),
        ("CustomerAdvance", 5_000_000, 0),
    ]
    assert (advance_row.remaining_minor, advance_row.status) == (0, "APPLIED")
    assert callback.target == "CRM"
    assert callback.status == "PENDING"
    payload = json.loads(callback.payload_json)
    assert payload["status"] == "PARTIAL"
    assert payload["paid_minor"] == 5_000_000
    assert payload["outstanding_minor"] == 6_100_000


def test_late_advance_applies_to_existing_invoice() -> None:
    assert create_invoice().status_code == 201
    response = advance(
        body={**ADVANCE, "sales_order_id": "SO-INV-1"},
        key="customer-advance:SO-INV-1",
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "APPLIED"
    assert body["remaining_minor"] == 0
    assert body["advance_applied_minor"] == 5_000_000
    assert body["applied_invoice_no"] == "INV-SO-INV-1"

    with engine.connect() as connection:
        invoice = connection.execute(
            text(
                "SELECT advance_applied_minor, status FROM invoices"
                " WHERE invoice_no = 'INV-SO-INV-1'"
            )
        ).one()
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["application_journal_entry_id"]},
        ).all()
        callback_count = connection.execute(
            text("SELECT count(*) FROM callback_attempts")
        ).scalar_one()

    assert (invoice.advance_applied_minor, invoice.status) == (5_000_000, "PARTIALLY_PAID")
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("CustomerAdvance", 5_000_000, 0),
        ("Piutang", 0, 5_000_000),
    ]
    assert callback_count == 1


def test_advance_can_fully_cover_invoice() -> None:
    assert advance(
        body={**ADVANCE, "amount_minor": 20_000_000},
        key="customer-advance:SO-DP-1:full",
    ).status_code == 201
    response = create_invoice(
        {**INVOICE, "sales_order_id": "SO-DP-1"},
        key="invoice:SO-DP-1:full",
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "PAID"
    assert body["receivable_minor"] == 0
    assert body["advance_applied_minor"] == 11_100_000

    with engine.connect() as connection:
        advance_row = connection.execute(
            text("SELECT remaining_minor, status FROM customer_advances")
        ).one()
        callback_rows = connection.execute(
            text("SELECT method, url, payload_json FROM callback_attempts ORDER BY id")
        ).all()
    assert (advance_row.remaining_minor, advance_row.status) == (8_900_000, "OPEN")
    assert [row.method for row in callback_rows] == ["POST", "PATCH"]
    payload = json.loads(callback_rows[0].payload_json)
    assert payload["status"] == "PAID"
    assert payload["paid_minor"] == 11_100_000
    assert payload["outstanding_minor"] == 0
    assert callback_rows[1].url.endswith("/sales-orders/SO-DP-1/status")
    assert json.loads(callback_rows[1].payload_json) == {"status": "COMPLETED"}


def refund(body: dict | None = None, key: str = "customer-advance-refund:SO-DP-1"):
    return client.post(
        "/v1/customer-advance-refunds",
        json=body or {"sales_order_id": "SO-DP-1", "refunded_on": "2026-11-30"},
        headers={**bearer(), "Idempotency-Key": key},
    )


def test_refund_reverses_open_advance_and_blocks_second_refund() -> None:
    assert advance().status_code == 201
    balance = scalar("SELECT remaining_minor FROM customer_advances WHERE sales_order_id = 'SO-DP-1'")

    response = refund()

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "REFUNDED" and body["amount_minor"] == balance
    assert scalar("SELECT status FROM customer_advances WHERE sales_order_id = 'SO-DP-1'") == "REFUNDED"
    assert scalar("SELECT remaining_minor FROM customer_advances WHERE sales_order_id = 'SO-DP-1'") == 0
    assert scalar(
        "SELECT credit_minor FROM journal_lines WHERE account = 'Kas'"
        " ORDER BY id DESC LIMIT 1"
    ) == balance
    again = refund(key="customer-advance-refund:SO-DP-1:second")
    assert again.status_code == 409 and again.json()["error"]["code"] == "ADVANCE_ALREADY_REFUNDED"


def test_refund_rejects_advance_already_applied_to_invoice() -> None:
    assert advance().status_code == 201
    assert create_invoice().status_code == 201  # SO-INV-1, bukan SO-DP-1
    applied = client.post(
        "/v1/customer-advances",
        json={**ADVANCE, "sales_order_id": "SO-INV-1"},
        headers={**bearer(), "Idempotency-Key": "customer-advance:SO-INV-1"},
    )
    assert applied.status_code == 201 and applied.json()["advance_applied_minor"] > 0

    response = refund({"sales_order_id": "SO-INV-1", "refunded_on": "2026-11-30"},
                      key="customer-advance-refund:SO-INV-1")

    assert response.status_code == 422 and response.json()["error"]["code"] == "ADVANCE_ALREADY_APPLIED"


def test_refund_unknown_advance_is_404() -> None:
    response = refund({"sales_order_id": "SO-NONE", "refunded_on": "2026-11-30"},
                      key="customer-advance-refund:SO-NONE")
    assert response.status_code == 404 and response.json()["error"]["code"] == "ADVANCE_NOT_FOUND"
