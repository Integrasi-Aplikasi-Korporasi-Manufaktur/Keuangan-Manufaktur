"""Demo HTTP end-to-end terhadap API yang sedang berjalan.

Pakai: API_BASE_URL=http://127.0.0.1:8000 uv run python examples/api_demo.py
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import date, timedelta
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def call(method: str, path: str, body: dict | None = None, headers: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(
        f"{BASE}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except HTTPError as error:
        return error.code, json.loads(error.read())


def token(client_id: str) -> str:
    status, body = call(
        "POST", "/oauth/token", {"client_id": client_id, "client_secret": "demo", "grant_type": "client_credentials"}
    )
    assert status == 200, (status, body)
    return str(body["access_token"])


def post(path: str, body: dict, token_value: str, key: str):
    return call(
        "POST",
        path,
        body,
        {"Authorization": f"Bearer {token_value}", "Idempotency-Key": key},
    )


def get(path: str, token_value: str):
    return call("GET", path, headers={"Authorization": f"Bearer {token_value}"})


def main() -> None:
    suffix = uuid.uuid4().hex[:8].upper()
    today = date.today()
    period = today.strftime("%Y-%m")
    sales_order = f"SO-DEMO-{suffix}"
    customer = f"CUST-DEMO-{suffix}"
    invoice_no = f"INV-{sales_order}"

    crm = token("crm-kel7")
    scm = token("scm-kel8")
    hrm = token("hrm-kel12")
    finance = token("fin-demo")

    status, invoice = post(
        "/v1/invoices",
        {
            "sales_order_id": sales_order,
            "customer_id": customer,
            "invoice_date": today.isoformat(),
            "term_days": 30,
            "items": [{"description": "Bracket", "quantity": 2, "unit_price_minor": 5_000_000}],
        },
        crm,
        f"invoice:{sales_order}",
    )
    assert status == 201, invoice
    assert invoice["total_minor"] == 11_100_000, invoice
    print("invoice", invoice_no, invoice["total_minor"])

    status, note = post(
        "/v1/credit-notes",
        {
            "complaint_id": f"CMP-{suffix}",
            "invoice_no": invoice_no,
            "issued_on": today.isoformat(),
            "amount_minor": 1_000_000,
        },
        crm,
        f"credit-note:CMP-{suffix}",
    )
    assert status == 201 and note["total_minor"] == 1_110_000, note
    print("credit-note", note["total_minor"], "sisa piutang", note["receivable_minor"])

    status, aging = get(
        f"/v1/reports/aging?as_of={(today + timedelta(days=60)).isoformat()}", crm
    )
    assert status == 200 and "buckets_minor" in aging, aging
    print("aging", aging["buckets_minor"])

    status, reservation = post(
        "/v1/budget-reservations",
        {
            "manpower_request_id": f"MR-{suffix}",
            "cost_center": "WH-01",
            "period": period,
            "headcount": 1,
            "estimated_salary_minor": 1_000_000,
            "currency": "IDR",
        },
        hrm,
        f"budget-reservation:MR-{suffix}",
    )
    assert status == 201, reservation
    print("budget", reservation["status"], reservation["remaining_minor"])

    po_code = f"PO-DEMO-{suffix}"
    status, order = post(
        "/v1/purchase-orders",
        {
            "po_code": po_code,
            "supplier_code": "SUP-001",
            "cost_center": "PRD-01",
            "period": period,
            "items": [{"item_code": "BRG-A", "qty": 100, "unit_price_minor": 100_000}],
            "currency": "IDR",
        },
        scm,
        f"purchase-order:{po_code}",
    )
    assert status == 201 and order["total_minor"] == 10_000_000, order
    print("purchase-order", po_code, order["total_minor"])

    gr_code = f"GR-DEMO-{suffix}"
    status, receipt = post(
        "/v1/goods-receipts",
        {
            "gr_code": gr_code,
            "po_code": po_code,
            "items": [{"item_code": "BRG-A", "qty": 100, "unit_price_minor": 100_000}],
            "ownership": "BUYER",
            "currency": "IDR",
        },
        scm,
        f"goods-receipt:{gr_code}",
    )
    assert status == 201, receipt
    print("goods-receipt", gr_code, receipt["status"])

    run_id = f"RUN-DEMO-{suffix}"
    status, payroll = post(
        "/v1/payroll-accruals",
        {
            "payroll_run_id": run_id,
            "period": period,
            "total_minor": 1_000_000,
            "lines": [{"cost_center": "WH-01", "amount_minor": 1_000_000}],
            "currency": "IDR",
        },
        hrm,
        f"payroll-accrual:{run_id}:{period}",
    )
    assert status == 201, payroll
    status, stored = get(f"/v1/payroll-accruals/{run_id}", hrm)
    assert status == 200 and stored["status"] == "POSTED", stored
    print("payroll", run_id, stored["status"])

    status, profit = get(f"/v1/reports/profit-loss?period={period}", finance)
    assert status == 200, profit
    status, balance = get(f"/v1/reports/balance-sheet?as_of={today.isoformat()}", finance)
    assert status == 200 and balance["balanced"] is True, balance
    status, dashboard = get(f"/v1/dashboard?period={period}", finance)
    assert status == 200, dashboard
    print("reports", profit["profit_minor"], "neraca seimbang:", balance["balanced"])
    print("TEST DONE")


if __name__ == "__main__":
    main()
