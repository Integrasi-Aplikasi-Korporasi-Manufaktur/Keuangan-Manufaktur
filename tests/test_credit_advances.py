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
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def advance(headers: dict[str, str] | None = None, body: dict | None = None, key: str = "customer-advance:SO-DP-1"):
    return client.post(
        "/v1/customer-advances",
        json=body or ADVANCE,
        headers={**(headers or bearer()), "Idempotency-Key": key},
    )


def create_invoice() -> None:
    response = client.post(
        "/v1/invoices",
        json=INVOICE,
        headers={**bearer(), "Idempotency-Key": "invoice:SO-INV-1"},
    )
    assert response.status_code == 201, response.text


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
    create_invoice()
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
