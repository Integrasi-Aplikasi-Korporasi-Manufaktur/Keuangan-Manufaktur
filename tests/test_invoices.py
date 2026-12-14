"""Seam HTTP invoice: jurnal, audit, idempotensi, dan persistensi."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from shared.db import engine

client = TestClient(app)
KEY = "invoice:SO-1001"
PAYLOAD = {
    "sales_order_id": "SO-1001",
    "customer_id": "CUST-01",
    "invoice_date": "2026-11-29",
    "term_days": 30,
    "items": [{"description": "Bracket", "quantity": 2, "unit_price_minor": 5_000_000}],
}


def bearer(client_id: str) -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def post(body: dict | None = None, key: str = KEY, headers: dict[str, str] | None = None):
    return client.post(
        "/v1/invoices",
        json=body or PAYLOAD,
        headers={**(headers or bearer("crm-kel7")), "Idempotency-Key": key},
    )


def scalar(query: str, params: dict | None = None) -> int:
    with engine.connect() as connection:
        return connection.execute(text(query), params or {}).scalar_one()


def test_posts_invoice_with_journal_and_audit() -> None:
    response = post(headers={**bearer("crm-kel7"), "X-Request-ID": "req-invoice-1"})

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["invoice_no"] == "INV-SO-1001"
    assert body["status"] == "ISSUED"
    assert body["due_date"] == "2026-12-29"
    assert body["currency"] == "IDR"
    assert (body["subtotal_minor"], body["tax_minor"], body["total_minor"]) == (
        10_000_000,
        1_100_000,
        11_100_000,
    )
    assert body["items"][0]["amount_minor"] == 10_000_000

    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
        audit = connection.execute(
            text("SELECT who, before_json, after_json, request_id FROM audit_events")
        ).one()

    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Piutang", 11_100_000, 0),
        ("Pendapatan", 0, 10_000_000),
        ("PPN Keluar", 0, 1_100_000),
    ]
    assert audit.who == "crm-kel7"
    assert audit.before_json == "{}"
    assert audit.request_id == "req-invoice-1"
    assert json.loads(audit.after_json)["invoice_no"] == "INV-SO-1001"
    assert "Bearer" not in audit.after_json
    assert response.headers["X-Request-ID"] == "req-invoice-1"


def test_same_key_and_payload_replays_without_new_rows() -> None:
    first = post()
    second = post()

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert scalar("SELECT count(*) FROM invoices") == 1
    assert scalar("SELECT count(*) FROM invoice_items") == 1
    assert scalar("SELECT count(*) FROM journal_entries") == 1
    assert scalar("SELECT count(*) FROM audit_events") == 1


def test_same_key_different_payload_is_409() -> None:
    post()
    changed = {
        **PAYLOAD,
        "items": [{"description": "Bracket", "quantity": 3, "unit_price_minor": 5_000_000}],
    }

    response = post(body=changed)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert scalar("SELECT count(*) FROM invoices") == 1


def test_second_invoice_for_same_sales_order_is_409() -> None:
    post()
    response = post(key="invoice:SO-1001:retry")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVOICE_EXISTS"


def test_missing_idempotency_key_is_400() -> None:
    response = client.post("/v1/invoices", json=PAYLOAD, headers=bearer("crm-kel7"))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_invoice_requires_ar_write_scope() -> None:
    response = post(headers=bearer("scm-kel8"))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_invoice_survives_engine_restart() -> None:
    first = post()
    engine.dispose()

    second = post()

    assert second.status_code == 201
    assert second.json() == first.json()
    assert scalar("SELECT count(*) FROM invoices") == 1
