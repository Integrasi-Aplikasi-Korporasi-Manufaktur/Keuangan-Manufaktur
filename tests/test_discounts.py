"""Seam HTTP kalkulasi diskon quotation."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def bearer(client_id: str = "crm-kel7") -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def calculate(items: list[dict], headers: dict | None = None):
    return client.post(
        "/v1/discounts/calculate",
        json={"customer_id": "CUST-001", "customer_type": "B2B", "items": items},
        headers=headers or bearer(),
    )


def test_quantity_tiers() -> None:
    response = calculate(
        [
            {"product_id": "OIL-001", "quantity": 500, "unit_price_minor": 45_000},
            {"product_id": "AIR-001", "quantity": 100, "unit_price_minor": 65_000},
            {"product_id": "FUL-001", "quantity": 99, "unit_price_minor": 50_000},
        ]
    )

    assert response.status_code == 200, response.text
    assert response.json()["items"] == [
        {"product_id": "OIL-001", "discount_percent": 10},
        {"product_id": "AIR-001", "discount_percent": 5},
        {"product_id": "FUL-001", "discount_percent": 0},
    ]


def test_duplicate_product_and_scope() -> None:
    duplicate = calculate(
        [
            {"product_id": "OIL-001", "quantity": 100, "unit_price_minor": 45_000},
            {"product_id": "OIL-001", "quantity": 200, "unit_price_minor": 45_000},
        ]
    )
    forbidden = calculate(
        [{"product_id": "OIL-001", "quantity": 100, "unit_price_minor": 45_000}],
        headers=bearer("hrm-kel12"),
    )

    assert duplicate.status_code == 400
    assert duplicate.json()["error"]["code"] == "DUPLICATE_PRODUCT"
    assert forbidden.status_code == 403
