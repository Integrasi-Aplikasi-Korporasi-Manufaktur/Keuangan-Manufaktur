"""Satu jalankan-check untuk slice payroll.

Memverifikasi BudgetReservation, PayrollAccrual, maker-checker, GET status,
dan callback PaymentStatus ke HRM.
"""

from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ["HRM_CALLBACK_BASE"] = "http://127.0.0.1:8083"

from keuangan_manufaktur import mock_api  # noqa: E402

HRM_CALLS: list[dict[str, object]] = []


class HRMHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        HRM_CALLS.append({"path": self.path, "body": json.loads(raw or b"{}")})
        data = b'{"ok":true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def call(
    method: str,
    url: str,
    body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, object]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urlopen(request, timeout=5) as response:  # noqa: S310 - alamat lokal demo
            return response.status, json.loads(response.read())
    except HTTPError as error:
        return error.code, json.loads(error.read())


def main() -> None:
    finance = ThreadingHTTPServer(("127.0.0.1", 8080), mock_api.Handler)
    hrm = ThreadingHTTPServer(("127.0.0.1", 8083), HRMHandler)
    for server in (finance, hrm):
        threading.Thread(target=server.serve_forever, daemon=True).start()

    try:
        base = "http://127.0.0.1:8080"
        status, token_body = call(
            "POST", f"{base}/oauth/token", {"client_id": "hrm-kel12", "client_secret": "demo"}
        )
        assert status == 200
        token = str(token_body["access_token"])
        auth = {"Authorization": f"Bearer {token}", "X-Request-ID": "req-payroll-001"}

        def post(path: str, body: dict[str, object], key: str) -> tuple[int, dict[str, object]]:
            return call("POST", f"{base}{path}", body, {**auth, "Idempotency-Key": key})

        # 1. Reservasi gaji: 2 x 6.500.000 = 13.000.000 per bulan.
        status, reservation = post(
            "/v1/budget-reservations",
            {
                "manpower_request_id": "MR-2026-001",
                "cost_center": "WH-01",
                "period": "2026-11",
                "headcount": 2,
                "estimated_salary_minor": 6_500_000,
                "currency": "IDR",
            },
            "budget-reservation:MR-2026-001",
        )
        assert status == 200
        assert reservation["reservation_id"] == "FIN-BGT-001"
        assert reservation["status"] == "APPROVED"
        assert reservation["remaining_minor"] == 287_000_000
        status, remaining = call("GET", f"{base}/v1/budgets/WH-01/remaining", headers=auth)
        assert status == 200 and remaining["remaining_minor"] == 287_000_000

        # 2. Anggaran kurang ditolak.
        status, rejected = post(
            "/v1/budget-reservations",
            {
                "manpower_request_id": "MR-BAD",
                "cost_center": "WH-01",
                "period": "2026-11",
                "headcount": 100,
                "estimated_salary_minor": 6_500_000,
                "currency": "IDR",
            },
            "budget-reservation:MR-BAD",
        )
        assert status == 422 and rejected["error"]["code"] == "BUDGET_INSUFFICIENT"

        # 3. PayrollAccrual diposting dengan jurnal beban dan utang gaji.
        lines = [
            {"cost_center": "WH-01", "amount_minor": 40_000_000},
            {"cost_center": "PRD-01", "amount_minor": 40_218_841},
        ]
        status, accrual = post(
            "/v1/payroll-accruals",
            {
                "payroll_run_id": "PAY-2026-11",
                "period": "2026-11",
                "total_minor": 80_218_841,
                "lines": lines,
                "currency": "IDR",
            },
            "payroll-accrual:PAY-2026-11:2026-11",
        )
        assert status == 200 and accrual["status"] == "POSTED"
        assert accrual["run_id"] == "PAY-2026-11"

        # 4. Total baris beda ditolak; status bisa dicek lewat GET.
        status, mismatch = post(
            "/v1/payroll-accruals",
            {
                "payroll_run_id": "PAY-BAD",
                "period": "2026-11",
                "total_minor": 80_218_841,
                "lines": [{"cost_center": "WH-01", "amount_minor": 1}],
                "currency": "IDR",
            },
            "payroll-accrual:PAY-BAD:2026-11",
        )
        assert status == 422 and mismatch["error"]["code"] == "PAYROLL_TOTAL_MISMATCH"
        status, read_back = call("GET", f"{base}/v1/payroll-accruals/PAY-2026-11", headers=auth)
        assert status == 200 and read_back["status"] == "POSTED"

        # 5. Maker membuat pembayaran, checker menyetujui.
        status, payment = post(
            "/v1/payments",
            {
                "reference_type": "PAYROLL",
                "reference_id": "PAY-2026-11",
                "amount_minor": 80_218_841,
                "currency": "IDR",
            },
            "payment:PAYROLL:PAY-2026-11",
        )
        assert status == 200 and payment["status"] == "PENDING_APPROVAL"
        status, approved = post(
            f"/v1/payments/{payment['payment_id']}/approve",
            {},
            f"payment-approve:{payment['payment_id']}",
        )
        assert status == 200 and approved["payment_status"] == "PAID"

        # 6. Callback PaymentStatus ke HRM memakai batch_code yang sama dengan run_id.
        for _ in range(40):
            if HRM_CALLS:
                break
            time.sleep(0.05)
        assert len(HRM_CALLS) == 1
        callback = HRM_CALLS[0]
        assert "payroll/PAY-2026-11/payment-callback" in str(callback["path"])
        assert callback["body"]["payment_status"] == "PAID"
        assert callback["body"]["batch_code"] == "PAY-2026-11"
        status, after_payment = call("GET", f"{base}/v1/payroll-accruals/PAY-2026-11", headers=auth)
        assert status == 200 and after_payment["status"] == "PAID"

        audit_text = json.dumps(mock_api.STATE["audit"])
        assert token not in audit_text
    finally:
        finance.shutdown()
        hrm.shutdown()
        finance.server_close()
        hrm.server_close()

    print("TEST DONE")


if __name__ == "__main__":
    main()
