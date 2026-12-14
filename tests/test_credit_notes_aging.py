"""Seam HTTP CreditNote dan laporan aging."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from shared.db import engine

client = TestClient(app)


def bearer(client_id: str = "crm-kel7") -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_invoice(
    sales_order_id: str = "SO-CN-1",
    customer_id: str = "CUST-01",
    invoice_date: str = "2026-11-19",
    term_days: int = 30,
    unit_price_minor: int = 10_000_000,
) -> dict:
    response = client.post(
        "/v1/invoices",
        json={
            "sales_order_id": sales_order_id,
            "customer_id": customer_id,
            "invoice_date": invoice_date,
            "term_days": term_days,
            "items": [
                {"description": "Komponen", "quantity": 1, "unit_price_minor": unit_price_minor}
            ],
        },
        headers={**bearer(), "Idempotency-Key": f"invoice:{sales_order_id}"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def credit_note(body: dict | None = None, key: str = "credit-note:CMP-1", headers: dict | None = None):
    return client.post(
        "/v1/credit-notes",
        json=body
        or {
            "complaint_id": "CMP-1",
            "invoice_no": "INV-SO-CN-1",
            "issued_on": "2026-11-25",
            "amount_minor": 2_250_000,
        },
        headers={**(headers or bearer()), "Idempotency-Key": key},
    )


def aging(as_of: str) -> dict:
    response = client.get(
        "/v1/reports/aging", params={"as_of": as_of}, headers=bearer()
    )
    assert response.status_code == 200, response.text
    return response.json()


def scalar(query: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(query)).scalar_one()


def test_credit_note_posts_journal_and_reduces_receivable() -> None:
    invoice = create_invoice()
    response = credit_note(headers={**bearer(), "X-Request-ID": "req-cn-1"})

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["invoice_no"] == "INV-SO-CN-1"
    assert (body["amount_minor"], body["tax_minor"], body["total_minor"]) == (
        2_250_000,
        247_500,
        2_497_500,
    )
    assert body["receivable_minor"] == invoice["total_minor"] - 2_497_500 == 8_602_500

    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
        audit = connection.execute(
            text(
                "SELECT who, after_json, request_id FROM audit_events"
                " WHERE what = 'credit-note.post CMP-1'"
            )
        ).one()

    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Retur Penjualan", 2_250_000, 0),
        ("PPN Keluar", 247_500, 0),
        ("Piutang", 0, 2_497_500),
    ]
    assert audit.who == "crm-kel7"
    assert audit.request_id == "req-cn-1"
    assert json.loads(audit.after_json)["credit_note_id"] == body["credit_note_id"]
    assert scalar("SELECT credited_minor FROM invoices") == 2_497_500


def test_credit_note_replays_and_conflicts() -> None:
    create_invoice()
    first = credit_note()
    second = credit_note()
    changed = credit_note(
        body={
            "complaint_id": "CMP-1",
            "invoice_no": "INV-SO-CN-1",
            "issued_on": "2026-11-25",
            "amount_minor": 2_000_000,
        }
    )

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert scalar("SELECT count(*) FROM credit_notes") == 1
    assert scalar("SELECT count(*) FROM journal_entries") == 2
    assert scalar("SELECT credited_minor FROM invoices") == 2_497_500


def test_credit_note_rejects_excess_and_unknown_invoice() -> None:
    create_invoice()
    excess = credit_note(
        body={
            "complaint_id": "CMP-BESAR",
            "invoice_no": "INV-SO-CN-1",
            "issued_on": "2026-11-25",
            "amount_minor": 20_000_000,
        }
    )
    unknown = credit_note(
        body={
            "complaint_id": "CMP-X",
            "invoice_no": "INV-TIDAK-ADA",
            "issued_on": "2026-11-25",
            "amount_minor": 1,
        },
        key="credit-note:CMP-X",
    )

    assert excess.status_code == 422
    assert excess.json()["error"]["code"] == "CREDIT_NOTE_EXCEEDS_RECEIVABLE"
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "INVOICE_NOT_FOUND"


def test_credit_note_survives_engine_restart() -> None:
    create_invoice()
    first = credit_note()
    engine.dispose()

    second = credit_note()

    assert second.status_code == 201
    assert second.json() == first.json()
    assert scalar("SELECT count(*) FROM credit_notes") == 1


def test_credit_note_requires_key_and_scope() -> None:
    create_invoice()
    no_key = client.post(
        "/v1/credit-notes",
        json={
            "complaint_id": "CMP-1",
            "invoice_no": "INV-SO-CN-1",
            "issued_on": "2026-11-25",
            "amount_minor": 2_250_000,
        },
        headers=bearer(),
    )
    no_scope = credit_note(headers=bearer("scm-kel8"))

    assert no_key.status_code == 400
    assert no_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert no_scope.status_code == 403


def test_aging_uses_due_date_buckets() -> None:
    create_invoice("SO-A", "CUST-AGING", "2026-12-01", 0, 1_000_000)
    create_invoice("SO-B", "CUST-AGING", "2026-11-15", 0, 1_000_000)
    create_invoice("SO-C", "CUST-AGING", "2026-10-15", 0, 1_000_000)
    create_invoice("SO-D", "CUST-AGING", "2026-09-01", 0, 1_000_000)

    body = aging("2026-12-31")

    assert body["buckets_minor"] == {
        "0-30": 1_110_000,
        "31-60": 1_110_000,
        "61-90": 1_110_000,
        ">90": 1_110_000,
    }
    customer = body["customers"][0]
    assert customer["customer_id"] == "CUST-AGING"
    assert customer["overdue_minor"] == 4_440_000


def test_aging_canonical_90_plus_bucket() -> None:
    create_invoice("SO-AGING", "CUST-BM-001", "2026-11-19", 30, 10_000_000)

    body = aging("2027-04-01")

    assert body["buckets_minor"][">90"] == 11_100_000
    assert body["customers"][0]["overdue_minor"] == 11_100_000
