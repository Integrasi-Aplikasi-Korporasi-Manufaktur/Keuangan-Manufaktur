"""Seam HTTP daftar dan detail jurnal read-only."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def bearer(client_id: str = "fin-demo") -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def invoice() -> dict:
    response = client.post(
        "/v1/invoices",
        json={
            "sales_order_id": "SO-JOURNAL-1",
            "customer_id": "CUST-01",
            "invoice_date": "2026-11-15",
            "term_days": 30,
            "items": [{"description": "Komponen", "quantity": 1, "unit_price_minor": 10_000_000}],
        },
        headers={**bearer("crm-kel7"), "Idempotency-Key": "invoice:SO-JOURNAL-1"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_list_filter_and_detail() -> None:
    created = invoice()
    listed = client.get(
        "/v1/journal-entries",
        headers=bearer(),
        params={"period": "2026-11", "account": "Piutang"},
    )
    detail = client.get(
        f"/v1/journal-entries/{created['journal_entry_id']}", headers=bearer()
    )

    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total"] == 1
    assert body["entries"][0]["entry_id"] == created["journal_entry_id"]
    assert body["entries"][0]["debit_minor"] == 11_100_000
    assert body["entries"][0]["credit_minor"] == 11_100_000
    assert body["entries"][0]["lines"][0] == {
        "account": "Piutang",
        "debit_minor": 11_100_000,
        "credit_minor": 0,
    }
    assert detail.status_code == 200
    assert detail.json() == body["entries"][0]


def test_empty_filter_and_errors() -> None:
    invoice()
    empty = client.get(
        "/v1/journal-entries", headers=bearer(), params={"account": "Tidak Ada"}
    )
    missing = client.get("/v1/journal-entries/999999", headers=bearer())
    invalid_period = client.get(
        "/v1/journal-entries", headers=bearer(), params={"period": "2026-1"}
    )
    forbidden = client.get("/v1/journal-entries", headers=bearer("hrm-kel12"))

    assert empty.status_code == 200
    assert empty.json()["total"] == 0
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "JOURNAL_ENTRY_NOT_FOUND"
    assert invalid_period.status_code == 400
    assert invalid_period.json()["error"]["code"] == "PERIOD_INVALID"
    assert forbidden.status_code == 403
