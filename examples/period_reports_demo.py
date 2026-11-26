"""Satu jalankan-check untuk slice period close dan laporan.

Membangun jurnal dari transaksi nyata, menutup periode, menolak mutasi setelah
close, lalu membaca laba rugi, neraca, aging, dan sisa anggaran.
"""

from __future__ import annotations

import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from keuangan_manufaktur import mock_api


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
    thread = threading.Thread(target=finance.serve_forever, daemon=True)
    thread.start()

    try:
        base = "http://127.0.0.1:8080"
        status, token_body = call(
            "POST", f"{base}/oauth/token", {"client_id": "crm-kel7", "client_secret": "demo"}
        )
        assert status == 200
        token = str(token_body["access_token"])
        auth = {"Authorization": f"Bearer {token}", "X-Request-ID": "req-close-2026-11"}

        def post(path: str, body: dict[str, object], key: str) -> tuple[int, dict[str, object]]:
            return call("POST", f"{base}{path}", body, {**auth, "Idempotency-Key": key})

        def get(path: str) -> tuple[int, dict[str, object]]:
            return call("GET", f"{base}{path}", headers=auth)

        # 1. Siapkan jurnal: biaya produksi, DP, invoice Utama, credit note, pelunasan.
        post(
            "/v1/production-costs",
            {"order_code": "SO-2026-0042", "amount_minor": 62_000_000, "currency": "IDR"},
            "production-cost:SO-2026-0042",
        )
        post(
            "/v1/credit-checks",
            {
                "sales_order_id": "SO-2026-0042",
                "customer_id": "CUST-BM-001",
                "credit_limit_minor": 150_000_000,
                "order_amount_minor": 90_000_000,
            },
            "credit-check:SO-2026-0042",
        )
        post(
            "/v1/customer-advances",
            {"sales_order_id": "SO-2026-0042", "amount_minor": 27_000_000, "currency": "IDR"},
            "customer-advance:SO-2026-0042",
        )
        status, invoice = post(
            "/v1/invoices",
            {
                "sales_order_id": "SO-2026-0042",
                "customer_id": "CUST-BM-001",
                "order_amount_minor": 90_000_000,
                "shipped_at": "2026-11-19T00:00:00Z",
                "term_days": 30,
                "status": "SHIPPED",
            },
            "invoice:SO-2026-0042",
        )
        assert status == 200 and invoice["receivable_minor"] == 72_900_000
        status, note = post(
            "/v1/credit-notes",
            {
                "complaint_id": "CMP-2026-006",
                "invoice_no": "INV-2026-0042",
                "amount_minor": 2_250_000,
                "currency": "IDR",
            },
            "credit-note:CMP-2026-006",
        )
        assert status == 200 and note["receivable_minor"] == 70_402_500
        status, payment = post(
            "/v1/payments",
            {
                "reference_type": "INVOICE",
                "reference_id": "INV-2026-0042",
                "amount_minor": 70_402_500,
                "currency": "IDR",
            },
            "payment:INVOICE:INV-2026-0042",
        )
        assert status == 200
        post(
            f"/v1/payments/{payment['payment_id']}/approve",
            {},
            f"payment-approve:{payment['payment_id']}",
        )

        # 2. Invoice lain yang sengaja belum dibayar untuk menguji aging.
        post(
            "/v1/credit-checks",
            {
                "sales_order_id": "SO-AGING",
                "customer_id": "CUST-BM-001",
                "credit_limit_minor": 150_000_000,
                "order_amount_minor": 10_000_000,
            },
            "credit-check:SO-AGING",
        )
        status, aging_invoice = post(
            "/v1/invoices",
            {
                "sales_order_id": "SO-AGING",
                "customer_id": "CUST-BM-001",
                "order_amount_minor": 10_000_000,
                "shipped_at": "2026-11-19T00:00:00Z",
                "term_days": 30,
                "status": "SHIPPED",
            },
            "invoice:SO-AGING",
        )
        assert status == 200 and aging_invoice["due_date"] == "2026-12-19"

        # 3. Jurnal vendor dan payroll.
        items = [{"item_code": "BRG-A", "qty": 250, "unit_price_minor": 72_000}]
        post(
            "/v1/purchase-orders",
            {"po_code": "PO-2026-0088", "supplier_code": "SUP-001", "items": items, "currency": "IDR"},
            "purchase-order:PO-2026-0088",
        )
        post(
            "/v1/goods-receipts",
            {
                "gr_code": "GR-2026-0091",
                "po_code": "PO-2026-0088",
                "items": [{**items[0], "lot_no": "LOT-2026-11-014"}],
                "ownership": "BUYER",
                "currency": "IDR",
            },
            "goods-receipt:GR-2026-0091",
        )
        status, bill = post(
            "/v1/vendor-bills",
            {
                "supplier_invoice_no": "VB-2026-0077",
                "po_code": "PO-2026-0088",
                "items": items,
                "currency": "IDR",
            },
            "vendor-bill:VB-2026-0077",
        )
        assert status == 200 and bill["payable_minor"] == 19_980_000
        status, vendor_payment = post(
            "/v1/payments",
            {
                "reference_type": "VENDOR_BILL",
                "reference_id": "VB-2026-0077",
                "amount_minor": 19_980_000,
                "currency": "IDR",
            },
            "payment:VENDOR_BILL:VB-2026-0077",
        )
        assert status == 200
        post(
            f"/v1/payments/{vendor_payment['payment_id']}/approve",
            {},
            f"payment-approve:{vendor_payment['payment_id']}",
        )
        status, accrual = post(
            "/v1/payroll-accruals",
            {
                "payroll_run_id": "PAY-2026-11",
                "period": "2026-11",
                "total_minor": 80_218_841,
                "lines": [
                    {"cost_center": "WH-01", "amount_minor": 40_000_000},
                    {"cost_center": "PRD-01", "amount_minor": 40_218_841},
                ],
                "currency": "IDR",
            },
            "payroll-accrual:PAY-2026-11:2026-11",
        )
        assert status == 200 and accrual["status"] == "POSTED"
        status, payroll_payment = post(
            "/v1/payments",
            {
                "reference_type": "PAYROLL",
                "reference_id": "PAY-2026-11",
                "amount_minor": 80_218_841,
                "currency": "IDR",
            },
            "payment:PAYROLL:PAY-2026-11",
        )
        assert status == 200
        post(
            f"/v1/payments/{payroll_payment['payment_id']}/approve",
            {},
            f"payment-approve:{payroll_payment['payment_id']}",
        )

        # 4. Laporan sebelum close.
        status, profit = get("/v1/reports/profit-loss?period=2026-11")
        assert status == 200
        assert profit["revenue_minor"] == 100_000_000
        assert profit["retur_minor"] == 2_250_000
        assert profit["hpp_minor"] == 62_000_000
        assert profit["salary_expense_minor"] == 80_218_841
        assert profit["profit_minor"] == -44_468_841
        status, balance = get("/v1/reports/balance-sheet?as_of=2026-12-31")
        assert status == 200 and balance["balanced"] is True
        assert balance["assets"]["Kas"] == 197_203_659
        assert balance["assets"]["Persediaan"] == 56_000_000
        assert balance["assets"]["Piutang"] == 11_100_000
        assert balance["liabilities"]["PPN Keluar"] == 10_752_500
        assert balance["equity_minor"] == 255_531_159
        status, aging_report = get(f"/v1/reports/aging?as_of={quote('2027-04-01')}")
        assert status == 200 and aging_report["buckets_minor"][">90"] == 11_100_000
        status, budget_report = get("/v1/reports/budget")
        assert status == 200 and budget_report["budgets"]["WH-01"] == 300_000_000

        # 5. Tutup buku: kunci 5 Desember 2026.
        status, closed = post("/v1/periods/2026-11/close", {}, "period-close:2026-11")
        assert status == 200 and closed["status"] == "CLOSED"
        assert closed["closed_at"] == "2026-12-05"
        status, rejected = post(
            "/v1/invoices",
            {
                "sales_order_id": "SO-AFTER-CLOSE",
                "customer_id": "CUST-BM-001",
                "order_amount_minor": 5_000_000,
                "shipped_at": "2026-11-25T00:00:00Z",
                "term_days": 30,
                "status": "SHIPPED",
            },
            "invoice:SO-AFTER-CLOSE",
        )
        assert status == 422 and rejected["error"]["code"] == "PERIOD_CLOSED"
        status, still_readable = get("/v1/reports/profit-loss?period=2026-11")
        assert status == 200 and still_readable["period"] == "2026-11"

        # 6. Buka kembali dengan persetujuan tertulis; audit log mencatatnya.
        mock_api.reopen_period("2026-11", "APPROVAL-2026-11-001")
        status, reopened = post(
            "/v1/invoices",
            {
                "sales_order_id": "SO-AFTER-CLOSE",
                "customer_id": "CUST-BM-001",
                "order_amount_minor": 5_000_000,
                "shipped_at": "2026-11-25T00:00:00Z",
                "term_days": 30,
                "status": "SHIPPED",
            },
            "invoice:SO-AFTER-CLOSE",
        )
        assert status == 200 and reopened["invoice_no"] == "INV-AFTER-CLOSE"
        assert any(
            event["what"] == "period-reopen" for event in mock_api.STATE["audit"]
        )
        assert token not in json.dumps(mock_api.STATE["audit"])
    finally:
        finance.shutdown()
        finance.server_close()

    print("TEST DONE")


if __name__ == "__main__":
    main()
