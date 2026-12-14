"""Seam HTTP reservasi anggaran dan sisa per cost center."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from shared.db import engine

client = TestClient(app)


def bearer(client_id: str) -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def reserve(body: dict | None = None, headers: dict | None = None, key: str = "budget-reservation:MR-1"):
    return client.post(
        "/v1/budget-reservations",
        json=body
        or {
            "manpower_request_id": "MR-1",
            "cost_center": "WH-01",
            "period": "2026-11",
            "headcount": 10,
            "estimated_salary_minor": 1_000_000,
            "currency": "IDR",
        },
        headers={**(headers or bearer("hrm-kel12")), "Idempotency-Key": key},
    )


# Migrasi 0022 dan 0023 menambah pagu demo 2026-12 dan 2027, jadi sisa tanpa periode menjumlah banyak periode; tes memakai 2026-11.
def remaining(cost_center: str = "WH-01", headers: dict | None = None, period: str | None = "2026-11"):
    params = {"period": period} if period else None
    return client.get(
        f"/v1/budgets/{cost_center}/remaining",
        params=params,
        headers=headers or bearer("hrm-kel12"),
    )


def scalar(query: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(query)).scalar_one()


def test_budget_reservation_and_remaining() -> None:
    before = remaining()
    response = reserve()

    assert before.status_code == 200
    assert before.json()["remaining_minor"] == 300_000_000
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "APPROVED"
    assert response.json()["remaining_minor"] == 290_000_000
    assert remaining().json()["remaining_minor"] == 290_000_000
    assert scalar("SELECT count(*) FROM budget_reservations") == 1


def test_hrm_payload_and_period_remaining() -> None:
    response = reserve(
        body={
            "manpower_request_id": "MR-HRM",
            "request_code": "MR-HRM",
            "cost_center": "WH-01",
            "department_code": "SCM",
            "period": "2026-11",
            "headcount": 2,
            "estimated_salary_minor": 5_000_000,
            "amount_minor": 10_000_000,
            "requester_system": "SCM",
            "position_title": "Operator",
            "reason": "Kenaikan volume",
            "currency": "IDR",
        },
        key="budget-reservation:MR-HRM",
    )

    assert response.status_code == 201, response.text
    assert response.json()["amount_minor"] == 10_000_000
    assert remaining(period="2026-11").json()["remaining_minor"] == 290_000_000
    assert remaining(period="2026-11").json()["period"] == "2026-11"
    missing_period = remaining(period="2031-01")
    assert missing_period.status_code == 404
    assert missing_period.json()["error"]["code"] == "BUDGET_NOT_FOUND"
    assert client.get(
        "/v1/reports/budget",
        params={"period": "2026-11"},
        headers=bearer("scm-kel8"),
    ).json()["budgets"] == {"CC-200": 200_000_000, "WH-01": 290_000_000}
    assert client.get(
        "/v1/reports/budget",
        params={"period": "2031-01"},
        headers=bearer("scm-kel8"),
    ).json()["budgets"] == {}
    # Migrasi 0023 menyalin pagu 2026-12 ke seluruh 2027.
    assert remaining(period="2027-12").json()["remaining_minor"] == 300_000_000

    mismatch = reserve(
        body={
            "manpower_request_id": "MR-MISMATCH",
            "cost_center": "WH-01",
            "period": "2026-11",
            "headcount": 2,
            "estimated_salary_minor": 5_000_000,
            "amount_minor": 1,
            "currency": "IDR",
        },
        key="budget-reservation:MR-MISMATCH",
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error"]["code"] == "PAYLOAD_INVALID"


def test_budget_reservation_is_idempotent_and_conflicts() -> None:
    first = reserve()
    second = reserve()
    changed = reserve(
        body={
            "manpower_request_id": "MR-1",
            "cost_center": "WH-01",
            "period": "2026-11",
            "headcount": 11,
            "estimated_salary_minor": 1_000_000,
            "currency": "IDR",
        }
    )

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert scalar("SELECT count(*) FROM budget_reservations") == 1


def test_insufficient_budget_leaves_no_partial_reservation() -> None:
    response = reserve(
        body={
            "manpower_request_id": "MR-BESAR",
            "cost_center": "WH-01",
            "period": "2026-11",
            "headcount": 400,
            "estimated_salary_minor": 1_000_000,
            "currency": "IDR",
        },
        key="budget-reservation:MR-BESAR",
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "BUDGET_INSUFFICIENT"
    assert scalar("SELECT count(*) FROM budget_reservations") == 0
    assert scalar("SELECT count(*) FROM audit_events") == 0
    assert remaining().json()["remaining_minor"] == 300_000_000


def test_material_reservation_and_report() -> None:
    response = client.post(
        "/v1/material-budget-reservations",
        json={
            "po_code": "PO-1",
            "cost_center": "CC-200",
            "period": "2026-11",
            "amount_minor": 200_000_000,
            "currency": "IDR",
        },
        headers={**bearer("scm-kel8"), "Idempotency-Key": "material-budget:PO-1"},
    )
    report = client.get("/v1/reports/budget", headers=bearer("scm-kel8"))
    period_report = client.get(
        "/v1/reports/budget",
        params={"period": "2026-11"},
        headers=bearer("scm-kel8"),
    )

    assert response.status_code == 201, response.text
    assert response.json()["remaining_minor"] == 0
    assert report.status_code == 200
    # Tanpa periode, laporan menjumlah semua periode: 2026-11, 2026-12, dan 2027 (migrasi 0022 dan 0023).
    assert report.json()["budgets"] == {"CC-200": 2_600_000_000, "WH-01": 4_200_000_000}
    assert period_report.json()["budgets"] == {"CC-200": 0, "WH-01": 300_000_000}


def test_unknown_cost_center_and_scope() -> None:
    unknown = remaining("TIDAK-ADA")
    no_scope = remaining(headers=bearer("crm-kel7"))

    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "COST_CENTER_NOT_FOUND"
    assert no_scope.status_code == 403
    assert client.get("/v1/reports/budget", headers=bearer("hrm-kel12")).status_code == 403
    assert client.get("/v1/reports/budget", headers=bearer("crm-kel7")).status_code == 403
    assert client.get("/v1/reports/budget", headers=bearer("scm-kel8")).status_code == 200


def test_reservation_survives_engine_restart() -> None:
    reserve()
    engine.dispose()

    assert remaining().json()["remaining_minor"] == 290_000_000
    assert scalar("SELECT count(*) FROM budget_reservations") == 1


PO_ITEM = [{"item_code": "BRG-A", "qty": 1000, "unit_price_minor": 100_000}]


def material_reservation(po_code: str = "PO-REUSE", amount_minor: int = 100_000_000, key: str | None = None):
    return client.post(
        "/v1/material-budget-reservations",
        json={
            "po_code": po_code,
            "cost_center": "CC-200",
            "period": "2026-11",
            "amount_minor": amount_minor,
            "currency": "IDR",
        },
        headers={
            **bearer("scm-kel8"),
            "Idempotency-Key": key or f"material-budget:{po_code}",
        },
    )


def purchase_order(po_code: str = "PO-REUSE", key: str | None = None):
    return client.post(
        "/v1/purchase-orders",
        json={
            "po_code": po_code,
            "supplier_code": "SUP-001",
            "cost_center": "CC-200",
            "period": "2026-11",
            "items": PO_ITEM,
            "currency": "IDR",
        },
        headers={
            **bearer("scm-kel8"),
            "Idempotency-Key": key or f"purchase-order:{po_code}",
        },
    )


def test_purchase_order_reuses_material_reservation() -> None:
    reserved = material_reservation()
    created = purchase_order()

    assert reserved.status_code == 201, reserved.text
    assert created.status_code == 201, created.text
    assert created.json()["budget_reservation_id"] == reserved.json()["reservation_id"]
    assert created.json()["remaining_minor"] == 100_000_000
    assert scalar("SELECT count(*) FROM budget_reservations") == 1
    assert scalar("SELECT amount_minor FROM budget_reservations") == 100_000_000


def test_material_reservation_reuses_purchase_order_reservation() -> None:
    created = purchase_order()
    reserved = material_reservation()

    assert created.status_code == 201, created.text
    assert reserved.status_code == 201, reserved.text
    assert reserved.json()["reservation_id"] == created.json()["budget_reservation_id"]
    assert reserved.json()["remaining_minor"] == 100_000_000
    assert scalar("SELECT count(*) FROM budget_reservations") == 1


def test_material_reservation_amount_mismatch_is_conflict() -> None:
    assert material_reservation(amount_minor=90_000_000).status_code == 201
    created = purchase_order()

    assert created.status_code == 409
    assert created.json()["error"]["code"] == "RESERVATION_AMOUNT_MISMATCH"
    assert scalar("SELECT count(*) FROM budget_reservations") == 1
