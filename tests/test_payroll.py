"""Seam HTTP PayrollAccrual, status run, dan callback HRM."""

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
TOTAL = 80_218_841


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/oauth/token":
            payload = json.dumps({"access_token": "hrm-token", "expires_in": 3600}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.server.requests.append(
            {"path": self.path, "headers": dict(self.headers), "body": body}
        )
        self.send_response(self.server.status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args) -> None:
        pass


@pytest.fixture
def hrm(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    server.status = 200
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("HRM_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("HRM_CLIENT_ID", "kel2_keuangan")
    monkeypatch.setenv("HRM_CLIENT_SECRET", "secret-kel2-keuangan")
    yield server
    server.shutdown()
    server.server_close()


def bearer(client_id: str) -> dict[str, str]:
    response = client.post("/oauth/token", json={"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def reserve_budget() -> None:
    response = client.post(
        "/v1/budget-reservations",
        json={
            "manpower_request_id": "MR-PAYROLL",
            "cost_center": "WH-01",
            "period": "2026-11",
            "headcount": 100,
            "estimated_salary_minor": 1_000_000,
            "currency": "IDR",
        },
        headers={**bearer("hrm-kel12"), "Idempotency-Key": "budget-reservation:MR-PAYROLL"},
    )
    assert response.status_code == 201, response.text


def payroll(body: dict | None = None, key: str = "payroll-accrual:RUN-1:2026-11", headers: dict | None = None):
    return client.post(
        "/v1/payroll-accruals",
        json=body
        or {
            "payroll_run_id": "RUN-1",
            "period": "2026-11",
            "total_minor": TOTAL,
            "lines": [{"cost_center": "WH-01", "amount_minor": TOTAL}],
            "currency": "IDR",
        },
        headers={**(headers or bearer("hrm-kel12")), "Idempotency-Key": key},
    )


def scalar(query: str) -> int:
    with engine.connect() as connection:
        return connection.execute(text(query)).scalar_one()


def test_payroll_accrual_posts_journal_and_releases_budget() -> None:
    reserve_budget()
    response = payroll()

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "POSTED"
    assert body["total_minor"] == TOTAL
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Beban Gaji", TOTAL, 0),
        ("Utang Gaji", 0, TOTAL),
    ]
    assert scalar("SELECT count(*) FROM budget_reservations WHERE released_at IS NOT NULL") == 1
    assert client.get(
        "/v1/payroll-accruals/RUN-1", headers=bearer("hrm-kel12")
    ).json()["status"] == "POSTED"


def test_hrm_payroll_payload_aggregates_by_cost_center() -> None:
    reserve_budget()
    response = payroll(
        body={
            "payroll_run_id": "RUN-HRM",
            "run_id": "RUN-HRM",
            "batch_code": "RUN-HRM",
            "period": "2026-11",
            "currency": "IDR",
            "total_net_minor": 5_000_000,
            "total_gross_minor": 5_400_000,
            "total_deductions_minor": 400_000,
            "lines": [
                {
                    "employee_code": "EMP-001",
                    "cost_center": "WH-01",
                    "net_salary_minor": 2_000_000,
                    "gross_salary_minor": 2_400_000,
                    "tax_pph21_minor": 400_000,
                },
                {
                    "employee_code": "EMP-002",
                    "cost_center": "WH-01",
                    "net_salary_minor": 1_000_000,
                },
                {
                    "employee_code": "EMP-003",
                    "cost_center": "CC-200",
                    "net_salary_minor": 2_000_000,
                },
            ],
        },
        key="payroll-accrual:RUN-HRM:2026-11",
    )

    assert response.status_code == 201, response.text
    assert response.json()["run_id"] == "RUN-HRM"
    assert response.json()["finance_ref"] == "FIN-RUN-HRM"
    assert response.json()["payment_status"] == "UNPAID"
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": response.json()["journal_entry_id"]},
        ).all()
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Beban Gaji", 3_400_000, 0),
        ("Beban Gaji", 2_000_000, 0),
        ("Utang Gaji", 0, 5_000_000),
        ("Utang PPh 21", 0, 400_000),
    ]
    status = client.get("/v1/payroll-accruals/RUN-HRM", headers=bearer("hrm-kel12")).json()
    assert status["payment_status"] == "UNPAID"
    assert status["finance_ref"] == "FIN-RUN-HRM"


def test_payroll_absent_deduction_reduces_salary_expense() -> None:
    reserve_budget()
    body = {
        "payroll_run_id": "RUN-ABSENT",
        "run_id": "RUN-ABSENT",
        "batch_code": "RUN-ABSENT",
        "period": "2026-11",
        "currency": "IDR",
        "total_net_minor": 1_600_000,
        "total_gross_minor": 2_400_000,
        "total_deductions_minor": 800_000,
        "lines": [
            {
                "employee_code": "EMP-001",
                "cost_center": "WH-01",
                "net_salary_minor": 1_600_000,
                "gross_salary_minor": 2_400_000,
                "tax_pph21_minor": 300_000,
                "bpjs_deduction_minor": 100_000,
                "absent_deduction_minor": 400_000,
            }
        ],
    }
    response = payroll(body=body, key="payroll-accrual:RUN-ABSENT:2026-11")
    assert response.status_code == 201, response.text
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": response.json()["journal_entry_id"]},
        ).all()
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Beban Gaji", 2_000_000, 0),
        ("Utang Gaji", 0, 1_600_000),
        ("Utang PPh 21", 0, 300_000),
        ("Utang BPJS", 0, 100_000),
    ]
    bad = payroll(
        body={**body, "payroll_run_id": "RUN-ABSENT-2", "run_id": "RUN-ABSENT-2",
              "batch_code": "RUN-ABSENT-2",
              "lines": [{**body["lines"][0], "gross_salary_minor": 2_300_000}]},
        key="payroll-accrual:RUN-ABSENT-2:2026-11",
    )
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "PAYROLL_COMPONENT_MISMATCH"


def test_payroll_total_mismatch_writes_nothing() -> None:
    reserve_budget()
    response = payroll(
        body={
            "payroll_run_id": "RUN-1",
            "period": "2026-11",
            "total_minor": 80_000_000,
            "lines": [{"cost_center": "WH-01", "amount_minor": TOTAL}],
            "currency": "IDR",
        }
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "PAYROLL_TOTAL_MISMATCH"
    assert scalar("SELECT count(*) FROM payroll_accruals") == 0
    assert scalar("SELECT count(*) FROM journal_entries") == 0
    assert scalar("SELECT count(*) FROM budget_reservations WHERE released_at IS NOT NULL") == 0


def test_payroll_rejects_non_idr_currency() -> None:
    response = payroll(
        body={
            "payroll_run_id": "RUN-USD",
            "period": "2026-11",
            "total_minor": TOTAL,
            "lines": [{"cost_center": "WH-01", "amount_minor": TOTAL}],
            "currency": "USD",
        },
        key="payroll-accrual:RUN-USD:2026-11",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PAYLOAD_INVALID"


def test_payroll_replay_and_duplicate() -> None:
    reserve_budget()
    first = payroll()
    second = payroll()
    duplicate = payroll(key="payroll-accrual:RUN-1:2026-11:retry")

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "PAYROLL_EXISTS"
    assert scalar("SELECT count(*) FROM payroll_accruals") == 1
    assert scalar("SELECT count(*) FROM journal_entries") == 1


def test_payroll_payment_and_hrm_callback(hrm) -> None:
    reserve_budget()
    accrual = payroll().json()
    payment = client.post(
        "/v1/payments",
        json={
            "reference_type": "PAYROLL",
            "reference_id": "RUN-1",
            "paid_on": "2026-12-01",
            "amount_minor": TOTAL,
        },
        headers={**bearer("fin-demo"), "Idempotency-Key": "payment:PAYROLL:RUN-1"},
    )
    assert payment.status_code == 201, payment.text

    approved = client.post(
        f"/v1/payments/{payment.json()['payment_id']}/approve",
        headers={
            **bearer("fin-checker"),
            "Idempotency-Key": f"payment-approve:{payment.json()['payment_id']}",
        },
    )

    assert approved.status_code == 200, approved.text
    assert approved.json()["reference_status"] == "PAID"
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": approved.json()["journal_entry_id"]},
        ).all()
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Utang Gaji", TOTAL, 0),
        ("Kas", 0, TOTAL),
    ]
    status = client.get("/v1/payroll-accruals/RUN-1", headers=bearer("hrm-kel12")).json()
    assert status["status"] == "PAID"
    assert status["paid_minor"] == TOTAL

    assert len(hrm.requests) == 1
    assert hrm.requests[0]["path"] == "/api/v1/external/payroll/RUN-1/payment-callback"
    assert hrm.requests[0]["headers"]["Idempotency-Key"] == f"payroll-payment:{payment.json()['payment_id']}"
    assert hrm.requests[0]["headers"]["Authorization"] == "Bearer hrm-token"
    assert hrm.requests[0]["body"]["payment_status"] == "PAID"
    assert hrm.requests[0]["body"]["finance_ref"] == "FIN-RUN-1"
    assert hrm.requests[0]["body"]["amount_minor"] == TOTAL


def test_hrm_callback_retry(hrm) -> None:
    hrm.status = 500
    reserve_budget()
    payroll()
    payment = client.post(
        "/v1/payments",
        json={
            "reference_type": "PAYROLL",
            "reference_id": "RUN-1",
            "paid_on": "2026-12-01",
            "amount_minor": TOTAL,
        },
        headers={**bearer("fin-demo"), "Idempotency-Key": "payment:PAYROLL:RUN-1"},
    ).json()
    approved = client.post(
        f"/v1/payments/{payment['payment_id']}/approve",
        headers={**bearer("fin-checker"), "Idempotency-Key": f"payment-approve:{payment['payment_id']}"},
    )
    assert approved.status_code == 200
    assert scalar("SELECT status FROM callback_attempts") == "PENDING"

    hrm.status = 200
    assert callbacks.retry_pending() == 1
    assert scalar("SELECT status FROM callback_attempts") == "SENT"
    assert len(hrm.requests) == 2
    assert hrm.requests[0]["headers"]["Idempotency-Key"] == hrm.requests[1]["headers"]["Idempotency-Key"]


def test_payroll_remits_pph21_and_bpjs() -> None:
    reserve_budget()
    response = payroll(
        body={
            "run_id": "RUN-TAX",
            "period": "2026-11",
            "total_net_minor": 5_000_000,
            "total_gross_minor": 6_000_000,
            "total_deductions_minor": 1_000_000,
            "lines": [
                {
                    "cost_center": "WH-01",
                    "net_salary_minor": 3_000_000,
                    "gross_salary_minor": 3_600_000,
                    "tax_pph21_minor": 400_000,
                    "bpjs_deduction_minor": 200_000,
                },
                {
                    "cost_center": "CC-200",
                    "net_salary_minor": 2_000_000,
                    "gross_salary_minor": 2_400_000,
                    "tax_pph21_minor": 300_000,
                    "bpjs_deduction_minor": 100_000,
                },
            ],
        },
        key="payroll-accrual:RUN-TAX:2026-11",
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["gross_minor"], body["pph21_minor"], body["bpjs_minor"]) == (
        6_000_000,
        700_000,
        300_000,
    )
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT account, debit_minor, credit_minor FROM journal_lines"
                " WHERE entry_id = :id ORDER BY id"
            ),
            {"id": body["journal_entry_id"]},
        ).all()
    assert [(line.account, line.debit_minor, line.credit_minor) for line in lines] == [
        ("Beban Gaji", 3_600_000, 0),
        ("Beban Gaji", 2_400_000, 0),
        ("Utang Gaji", 0, 5_000_000),
        ("Utang PPh 21", 0, 700_000),
        ("Utang BPJS", 0, 300_000),
    ]

    for reference_type, amount in (("PAYROLL_PPH21", 700_000), ("PAYROLL_BPJS", 300_000)):
        created = client.post(
            "/v1/payments",
            json={
                "reference_type": reference_type,
                "reference_id": "RUN-TAX",
                "paid_on": "2026-12-01",
                "amount_minor": amount,
            },
            headers={
                **bearer("fin-demo"),
                "Idempotency-Key": f"payment:{reference_type}:RUN-TAX",
            },
        )
        assert created.status_code == 201, created.text
        approved = client.post(
            f"/v1/payments/{created.json()['payment_id']}/approve",
            headers={
                **bearer("fin-checker"),
                "Idempotency-Key": f"payment-approve:{created.json()['payment_id']}",
            },
        )
        assert approved.status_code == 200, approved.text
        with engine.connect() as connection:
            remittance_lines = connection.execute(
                text(
                    "SELECT account, debit_minor, credit_minor FROM journal_lines"
                    " WHERE entry_id = :id ORDER BY id"
                ),
                {"id": approved.json()["journal_entry_id"]},
            ).all()
        expected_account = "Utang PPh 21" if reference_type == "PAYROLL_PPH21" else "Utang BPJS"
        assert [(line.account, line.debit_minor, line.credit_minor) for line in remittance_lines] == [
            (expected_account, amount, 0),
            ("Kas", 0, amount),
        ]

    status = client.get("/v1/payroll-accruals/RUN-TAX", headers=bearer("hrm-kel12")).json()
    assert status["paid_pph21_minor"] == 700_000
    assert status["paid_bpjs_minor"] == 300_000
    assert status["pph21_remaining_minor"] == 0
    assert status["bpjs_remaining_minor"] == 0
    assert status["paid_minor"] == 0


def test_payroll_persists_and_requires_scope() -> None:
    reserve_budget()
    payroll()
    engine.dispose()

    status = client.get("/v1/payroll-accruals/RUN-1", headers=bearer("hrm-kel12"))
    forbidden = payroll(headers=bearer("crm-kel7"))

    assert status.status_code == 200
    assert status.json()["total_minor"] == TOTAL
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
