"""Seam HTTP period close, reopen, dan laporan dari jurnal."""

from __future__ import annotations

import json
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from shared.db import engine

client = TestClient(app)

ENTRIES = [
    ("2026-01", "2026-01-01", "saldo awal simulasi", [
        ("Kas", 200_000_000, 0),
        ("Persediaan", 100_000_000, 0),
        ("Ekuitas", 0, 300_000_000),
    ]),
    ("2026-11", "2026-11-19", "invoice penjualan (seed)", [
        ("Piutang", 111_000_000, 0),
        ("Pendapatan", 0, 100_000_000),
        ("PPN Keluar", 0, 11_000_000),
    ]),
    ("2026-11", "2026-11-19", "DP dipotong (seed)", [
        ("CustomerAdvance", 27_000_000, 0),
        ("Piutang", 0, 27_000_000),
    ]),
    ("2026-11", "2026-11-19", "HPP (seed)", [
        ("HPP", 62_000_000, 0),
        ("Persediaan", 0, 62_000_000),
    ]),
    ("2026-11", "2026-11-19", "credit note (seed)", [
        ("Retur Penjualan", 2_250_000, 0),
        ("Piutang", 0, 2_250_000),
    ]),
    ("2026-11", "2026-11-20", "pembayaran invoice (seed)", [
        ("Kas", 81_750_000, 0),
        ("Piutang", 0, 81_750_000),
    ]),
    ("2026-11", "2026-11-25", "utang vendor (seed)", [
        ("Persediaan", 19_980_000, 0),
        ("Utang Usaha", 0, 19_980_000),
    ]),
    ("2026-11", "2026-11-26", "pembayaran vendor (seed)", [
        ("Utang Usaha", 19_980_000, 0),
        ("Kas", 0, 19_980_000),
    ]),
    ("2026-11", "2026-11-30", "accrual gaji (seed)", [
        ("Beban Gaji", 80_218_841, 0),
        ("Utang Gaji", 0, 80_218_841),
    ]),
    ("2026-12", "2026-12-01", "pembayaran payroll (seed)", [
        ("Utang Gaji", 80_218_841, 0),
        ("Kas", 0, 80_218_841),
    ]),
]


def bearer(client_id: str = "fin-demo") -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed_journal() -> None:
    with engine.begin() as connection:
        for period, posted_on, memo, lines in ENTRIES:
            entry_id = connection.execute(
                text(
                    "INSERT INTO journal_entries (period, posted_on, memo)"
                    " VALUES (:period, :posted_on, :memo) RETURNING id"
                ),
                {"period": period, "posted_on": posted_on, "memo": memo},
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)"
                    " VALUES (:entry_id, :account, :debit, :credit)"
                ),
                [
                    {"entry_id": entry_id, "account": account, "debit": debit, "credit": credit}
                    for account, debit, credit in lines
                ],
            )


def close(period: str = "2026-01"):
    return client.post(
        f"/v1/periods/{period}/close",
        headers={**bearer(), "X-Request-ID": f"req-close-{period}"},
    )


def test_profit_loss_matches_canonical_numbers() -> None:
    seed_journal()

    response = client.get(
        "/v1/reports/profit-loss", params={"period": "2026-11"}, headers=bearer()
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "period": "2026-11",
        "revenue_minor": 100_000_000,
        "retur_minor": 2_250_000,
        "hpp_minor": 62_000_000,
        "salary_expense_minor": 80_218_841,
        "repair_expense_minor": 0,
        "profit_minor": -44_468_841,
    }


def test_balance_sheet_matches_canonical_numbers() -> None:
    seed_journal()

    body = client.get(
        "/v1/reports/balance-sheet", params={"as_of": "2026-12-31"}, headers=bearer()
    ).json()

    assert body["assets"] == {
        "Kas": 181_551_159,
        "Piutang": 0,
        "Persediaan": 57_980_000,
        "PPN Masukan": 0,
    }
    assert body["liabilities"] == {
        "Utang Usaha": 0,
        "Utang Gaji": 0,
        "Utang PPh 21": 0,
        "Utang BPJS": 0,
        "CustomerAdvance": -27_000_000,
        "PPN Keluar": 11_000_000,
    }
    assert body["equity_minor"] == 255_531_159
    assert body["total_assets_minor"] == 239_531_159
    assert body["total_liabilities_equity_minor"] == 239_531_159
    assert body["balanced"] is True


def test_close_is_idempotent_and_audited() -> None:
    first = close()
    second = close()

    assert first.status_code == 200, first.text
    assert first.json()["status"] == "CLOSED"
    assert first.json()["closed_by"] == "fin-demo"
    assert second.status_code == 200
    assert second.json() == first.json()

    with engine.connect() as connection:
        audit = connection.execute(
            text("SELECT who, what, request_id FROM audit_events WHERE what = 'period.close 2026-01'")
        ).all()
    assert len(audit) == 1
    assert audit[0].who == "fin-demo"
    assert audit[0].request_id == "req-close-2026-01"


def test_closed_period_blocks_money_mutations() -> None:
    assert close().status_code == 200

    invoice = client.post(
        "/v1/invoices",
        json={
            "sales_order_id": "SO-JAN",
            "customer_id": "CUST-01",
            "invoice_date": "2026-01-15",
            "term_days": 30,
            "items": [{"description": "Komponen", "quantity": 1, "unit_price_minor": 1_000_000}],
        },
        headers={**bearer(), "Idempotency-Key": "invoice:SO-JAN"},
    )
    advance = client.post(
        "/v1/customer-advances",
        json={
            "sales_order_id": "SO-JAN-DP",
            "customer_id": "CUST-01",
            "received_on": "2026-01-20",
            "amount_minor": 1_000_000,
        },
        headers={**bearer(), "Idempotency-Key": "customer-advance:SO-JAN-DP"},
    )

    assert invoice.status_code == 422
    assert invoice.json()["error"]["code"] == "PERIOD_CLOSED"
    assert advance.status_code == 422
    assert advance.json()["error"]["code"] == "PERIOD_CLOSED"


def test_reopen_requires_approval_and_writes_audit() -> None:
    assert close().status_code == 200

    reopened = client.post(
        "/v1/periods/2026-01/reopen",
        json={"approval_ref": "APR-2026-01"},
        headers=bearer(),
    )
    again = client.post(
        "/v1/periods/2026-01/reopen",
        json={"approval_ref": "APR-2026-01"},
        headers=bearer(),
    )

    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["status"] == "OPEN"
    assert reopened.json()["approval_ref"] == "APR-2026-01"
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "PERIOD_NOT_CLOSED"

    with engine.connect() as connection:
        audit = connection.execute(
            text(
                "SELECT who, before_json, after_json FROM audit_events"
                " WHERE what = 'period.reopen 2026-01'"
            )
        ).one()
    assert audit.who == "fin-demo"
    assert json.loads(audit.before_json)["status"] == "CLOSED"
    assert json.loads(audit.after_json)["approval_ref"] == "APR-2026-01"


def test_reopened_period_accepts_mutations() -> None:
    assert close().status_code == 200
    assert client.post(
        "/v1/periods/2026-01/reopen",
        json={"approval_ref": "APR-2026-01"},
        headers=bearer(),
    ).status_code == 200

    invoice = client.post(
        "/v1/invoices",
        json={
            "sales_order_id": "SO-JAN-OK",
            "customer_id": "CUST-01",
            "invoice_date": "2026-01-15",
            "term_days": 30,
            "items": [{"description": "Komponen", "quantity": 1, "unit_price_minor": 1_000_000}],
        },
        headers={**bearer(), "Idempotency-Key": "invoice:SO-JAN-OK"},
    )

    assert invoice.status_code == 201, invoice.text


def test_close_too_early_and_invalid_period() -> None:
    current = date.today().strftime("%Y-%m")
    too_early = close(current)
    invalid = close("2026-1")

    assert too_early.status_code == 422
    assert too_early.json()["error"]["code"] == "PERIOD_CLOSE_TOO_EARLY"
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "PERIOD_INVALID"


def test_reports_require_internal_scope() -> None:
    response = client.get("/v1/reports/profit-loss", headers=bearer("crm-kel7"))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
