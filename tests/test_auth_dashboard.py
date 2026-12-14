"""Token per divisi dan dashboard JSON dari PostgreSQL."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from shared.db import engine

client = TestClient(app)
DIVISIONS = ["crm-kel7", "scm-kel8", "hrm-kel12", "fin-demo"]


def bearer(client_id: str, secret: str = "demo") -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": secret, "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.mark.parametrize("client_id", DIVISIONS)
def test_each_division_gets_scoped_token(client_id: str) -> None:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    assert "dashboard:read" in body["scope"].split(",")


def test_wrong_secret_and_unknown_client_are_401() -> None:
    wrong = client.post("/oauth/token", json={"client_id": "fin-demo", "client_secret": "salah", "grant_type": "client_credentials"})
    unknown = client.post("/oauth/token", json={"client_id": "tidak-ada", "client_secret": "demo", "grant_type": "client_credentials"})
    assert wrong.status_code == 401
    assert unknown.status_code == 401
    assert wrong.json()["error"]["code"] == "UNAUTHORIZED"


def test_dashboard_requires_token() -> None:
    response = client.get("/v1/dashboard")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_api_key_header_is_rejected() -> None:
    response = client.get("/v1/dashboard", headers={"X-API-Key": "kunci-keuangan-demo"})
    rejected = client.post(
        "/v1/invoices",
        headers={"X-API-Key": "kunci-keuangan-demo", "Idempotency-Key": "invoice:API-KEY"},
        json={
            "sales_order_id": "SO-API-KEY",
            "customer_id": "CUST-01",
            "invoice_date": "2026-11-29",
            "term_days": 30,
            "items": [{"description": "Bracket", "quantity": 1, "unit_price_minor": 1}],
        },
    )
    invalid_bearer = client.get(
        "/v1/dashboard",
        headers={"Authorization": "Bearer tidak-valid", "X-API-Key": "kunci-keuangan-demo"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert rejected.status_code == 401
    assert invalid_bearer.status_code == 401


def test_token_requires_client_credentials_grant() -> None:
    missing = client.post("/oauth/token", json={"client_id": "fin-demo", "client_secret": "demo"})
    empty = client.post(
        "/oauth/token",
        json={"client_id": "fin-demo", "client_secret": "demo", "grant_type": ""},
    )
    wrong = client.post(
        "/oauth/token",
        json={"client_id": "fin-demo", "client_secret": "demo", "grant_type": "password"},
    )

    assert missing.status_code == 400
    assert empty.status_code == 400
    assert wrong.status_code == 400


def test_unknown_api_key_is_401() -> None:
    response = client.get("/v1/dashboard", headers={"X-API-Key": "tidak-ada"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_dashboard_rejects_missing_scope() -> None:
    headers = bearer("crm-kel7")
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE api_clients SET scopes = 'ar:write' WHERE client_id = 'crm-kel7'")
        )
    try:
        response = client.get("/v1/dashboard", headers=headers)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"
    finally:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE api_clients SET scopes = 'dashboard:read,ar:write'"
                    " WHERE client_id = 'crm-kel7'"
                )
            )


def seed_ledger() -> None:
    with engine.begin() as connection:
        entry_id = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES ('2026-01', '2026-01-01', 'saldo awal') RETURNING id"
            )
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor) VALUES"
                " (:id, 'Kas', 200000000, 0), (:id, 'Persediaan', 100000000, 0),"
                " (:id, 'Ekuitas', 0, 300000000)"
            ),
            {"id": entry_id},
        )
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES ('fin-demo', 'seed', '{}', '{\"amount_minor\": 300000000}', 'seed-1')"
            )
        )


def test_dashboard_shape_and_numbers() -> None:
    seed_ledger()
    body = client.get("/v1/dashboard", headers=bearer("fin-demo"), params={"period": "2026-01"}).json()

    assert set(body) == {
        "period",
        "as_of",
        "summary",
        "receivables",
        "payables",
        "payments",
        "budgets",
        "budget_periods",
        "budget_reservations",
        "advances",
        "credit_notes",
        "vendor_debit_notes",
        "production",
        "payroll",
        "journal",
        "audit",
        "profit_loss",
        "balance_sheet",
    }
    assert body["journal"][0]["lines"][0] == {"account": "Kas", "debit": 200000000, "credit": 0}
    assert body["audit"][0]["request_id"] == "seed-1"
    assert body["profit_loss"]["profit_minor"] == 0
    assert body["balance_sheet"]["total_assets_minor"] == 300000000
    assert body["balance_sheet"]["total_liabilities_equity_minor"] == 300000000
    assert body["summary"]["cash_minor"] == 200000000
    assert body["summary"]["receivables_minor"] == 0
    # Jumlah semua periode: 2026-11, 2026-12, dan 2027 (migrasi 0022 dan 0023), masing-masing Rp500 juta per periode.
    assert body["summary"]["budget_remaining_minor"] == 7000000000
    # budget_periods disaring per periode; 2026-01 tidak punya pagu, jadi bentuknya dicek tanpa filter.
    assert body["budget_periods"] == []
    all_periods = client.get("/v1/dashboard", headers=bearer("fin-demo")).json()["budget_periods"]
    assert all_periods, "budget per periode harus terisi"
    assert set(all_periods[0]) == {
        "cost_center",
        "period",
        "total_minor",
        "committed_minor",
        "released_minor",
        "remaining_minor",
    }
    for row in all_periods:
        assert row["remaining_minor"] == row["total_minor"] - row["committed_minor"]
    assert body["advances"]["outstanding_minor"] == sum(
        item["remaining_minor"] for item in body["advances"]["items"]
    )
    assert body["receivables"]["buckets_minor"] == {
        "0-30": 0,
        "31-60": 0,
        "61-90": 0,
        ">90": 0,
    }
    assert body["payments"]["pending"] == []


def test_dashboard_survives_engine_restart() -> None:
    seed_ledger()
    headers = bearer("fin-demo")
    before = client.get("/v1/dashboard", headers=headers).json()
    engine.dispose()
    after = client.get("/v1/dashboard", headers=headers).json()
    assert after == before


def test_database_down_is_503_not_500(monkeypatch) -> None:
    import features.dashboard.postgres as dashboard_postgres
    import shared.auth as auth_module
    import app.main as main_module
    from sqlalchemy.exc import OperationalError

    headers = bearer("fin-demo")

    class Down:
        def connect(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("down"))

        def begin(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("down"))

    monkeypatch.setattr(dashboard_postgres, "engine", Down())
    monkeypatch.setattr(auth_module, "engine", Down())
    monkeypatch.setattr(main_module, "engine", Down())
    dashboard = client.get("/v1/dashboard", headers=headers)
    assert dashboard.status_code == 503, dashboard.text
    assert dashboard.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    token = client.post("/oauth/token", json={"client_id": "fin-demo", "client_secret": "demo", "grant_type": "client_credentials"})
    assert token.status_code == 503, token.text
    assert token.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert client.get("/healthz").status_code == 503


def test_dashboard_budget_periods_and_reservations() -> None:
    body = client.get("/v1/dashboard", headers=bearer("fin-demo")).json()
    rows = body["budget_periods"]
    assert rows
    assert {row["period"] for row in rows} == {"2026-11", "2026-12"} | {
        f"2027-{month:02d}" for month in range(1, 13)
    }
    for row in rows:
        assert row["remaining_minor"] == row["total_minor"] - row["committed_minor"]

    filtered = client.get(
        "/v1/dashboard", headers=bearer("fin-demo"), params={"period": "2026-12"}
    ).json()
    assert filtered["budget_periods"]
    assert {row["period"] for row in filtered["budget_periods"]} == {"2026-12"}
    assert all(row["period"] == "2026-12" for row in filtered["budget_reservations"])
