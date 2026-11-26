"""Satu jalankan-check untuk slice vendor.

Memverifikasi tiga-way match, pelepasan anggaran, konsinyasi, biaya produksi,
pembayaran vendor, dan callback VendorDebitNote ke SCM.
"""

from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ["SCM_CALLBACK_BASE"] = "http://127.0.0.1:8082"

from keuangan_manufaktur import mock_api  # noqa: E402

SCM_CALLS: list[dict[str, object]] = []


class SCMHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        SCM_CALLS.append(
            {"path": self.path, "body": json.loads(raw or b"{}")}
        )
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
    scm = ThreadingHTTPServer(("127.0.0.1", 8082), SCMHandler)
    for server in (finance, scm):
        threading.Thread(target=server.serve_forever, daemon=True).start()

    try:
        base = "http://127.0.0.1:8080"
        status, token_body = call(
            "POST", f"{base}/oauth/token", {"client_id": "scm-kel8", "client_secret": "demo"}
        )
        assert status == 200
        token = str(token_body["access_token"])
        auth = {"Authorization": f"Bearer {token}", "X-Request-ID": "req-vendor-0088"}

        def post(path: str, body: dict[str, object], key: str) -> tuple[int, dict[str, object]]:
            return call("POST", f"{base}{path}", body, {**auth, "Idempotency-Key": key})

        # 1. Reservasi anggaran bahan saat PO dibuat.
        status, reservation = post(
            "/v1/material-budget-reservations",
            {
                "po_code": "PO-2026-0088",
                "cost_center": "PRD-01",
                "period": "2026-11",
                "amount_minor": 18_000_000,
                "currency": "IDR",
            },
            "material-budget:PO-2026-0088",
        )
        assert status == 200 and reservation["status"] == "APPROVED"
        assert reservation["remaining_minor"] == 182_000_000

        # 2. PO dan GR: 250 x 72000 = 18000000.
        items = [{"item_code": "BRG-A", "qty": 250, "unit_price_minor": 72_000}]
        status, order = post(
            "/v1/purchase-orders",
            {
                "po_code": "PO-2026-0088",
                "supplier_code": "SUP-001",
                "items": items,
                "currency": "IDR",
            },
            "purchase-order:PO-2026-0088",
        )
        assert status == 200 and order["total_minor"] == 18_000_000
        status, receipt = post(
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
        assert status == 200 and receipt["ownership"] == "BUYER"

        # 3. Vendor bill lolos three-way match, PPN 11%, utang diakui.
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
        assert status == 200 and bill["subtotal_minor"] == 18_000_000
        assert bill["ppn_minor"] == 1_980_000
        assert bill["payable_minor"] == 19_980_000
        assert bill["budget_released_minor"] == 18_000_000

        # 4. Selisih kuantitas ditolak 422.
        status, mismatch = post(
            "/v1/vendor-bills",
            {
                "supplier_invoice_no": "VB-BAD",
                "po_code": "PO-2026-0088",
                "items": [{"item_code": "BRG-A", "qty": 249, "unit_price_minor": 72_000}],
                "currency": "IDR",
            },
            "vendor-bill:VB-BAD",
        )
        assert status == 422 and mismatch["error"]["code"] == "THREE_WAY_MATCH_FAILED"

        # 5. Pembayaran vendor penuh dan callback status ke SCM.
        status, payment = post(
            "/v1/payments",
            {
                "reference_type": "VENDOR_BILL",
                "reference_id": "VB-2026-0077",
                "amount_minor": 19_980_000,
                "currency": "IDR",
            },
            "payment:VENDOR_BILL:VB-2026-0077",
        )
        assert status == 200 and payment["status"] == "PENDING_APPROVAL"
        status, approved = post(
            f"/v1/payments/{payment['payment_id']}/approve",
            {},
            f"payment-approve:{payment['payment_id']}",
        )
        assert status == 200 and approved["payment_status"] == "PAID"
        for _ in range(40):
            if SCM_CALLS:
                break
            time.sleep(0.05)
        assert any("vendor-bills/VB-2026-0077/status" in str(c["path"]) for c in SCM_CALLS)
        bill_callback = next(c for c in SCM_CALLS if "vendor-bills" in str(c["path"]))
        assert bill_callback["body"]["payment_status"] == "PAID"

        # 6. Biaya produksi per order.
        status, cost = post(
            "/v1/production-costs",
            {
                "order_code": "SO-2026-0042",
                "amount_minor": 62_000_000,
                "currency": "IDR",
            },
            "production-cost:SO-2026-0042",
        )
        assert status == 200 and cost["status"] == "RECORDED"

        # 7. Konsinyasi: 50 diterima, 20 dikonsumsi -> utang dan HPP baru di sini.
        consignment_items = [{"item_code": "CLUTCH-KIT", "qty": 50, "unit_price_minor": 85_000}]
        post(
            "/v1/purchase-orders",
            {
                "po_code": "PO-2026-0089",
                "supplier_code": "SUP-002",
                "items": consignment_items,
                "currency": "IDR",
            },
            "purchase-order:PO-2026-0089",
        )
        post(
            "/v1/goods-receipts",
            {
                "gr_code": "GR-2026-0092",
                "po_code": "PO-2026-0089",
                "items": [{**consignment_items[0], "lot_no": "LOT-CONS-001"}],
                "ownership": "SUPPLIER",
                "currency": "IDR",
            },
            "goods-receipt:GR-2026-0092",
        )
        status, rejected_bill = post(
            "/v1/vendor-bills",
            {
                "supplier_invoice_no": "VB-CONS-BAD",
                "po_code": "PO-2026-0089",
                "items": [{"item_code": "CLUTCH-KIT", "qty": 50, "unit_price_minor": 85_000}],
                "currency": "IDR",
            },
            "vendor-bill:VB-CONS-BAD",
        )
        assert status == 422 and rejected_bill["error"]["code"] == "CONSIGNMENT_REQUIRES_CONSUMPTION"
        status, consumed = post(
            "/v1/material-consumptions",
            {
                "consumption_id": "CONS-001",
                "po_code": "PO-2026-0089",
                "gr_code": "GR-2026-0092",
                "item_code": "CLUTCH-KIT",
                "qty": 20,
                "unit_price_minor": 85_000,
                "currency": "IDR",
            },
            "material-consumption:CONS-001",
        )
        assert status == 200
        assert consumed["amount_minor"] == 1_700_000
        assert consumed["ppn_minor"] == 187_000
        assert consumed["payable_minor"] == 1_887_000
        assert consumed["hpp_minor"] == 1_700_000

        # 8. VendorDebitNote dari komplain kualitas dikirim ke SCM.
        post(
            "/v1/credit-checks",
            {
                "sales_order_id": "SO-VDN",
                "customer_id": "CUST-BM-001",
                "credit_limit_minor": 150_000_000,
                "order_amount_minor": 90_000_000,
            },
            "credit-check:SO-VDN",
        )
        post(
            "/v1/invoices",
            {
                "sales_order_id": "SO-VDN",
                "customer_id": "CUST-BM-001",
                "order_amount_minor": 90_000_000,
                "shipped_at": "2026-11-19T00:00:00Z",
                "term_days": 30,
                "status": "SHIPPED",
            },
            "invoice:SO-VDN",
        )
        status, note = post(
            "/v1/credit-notes",
            {
                "complaint_id": "CMP-2026-006",
                "invoice_no": "INV-VDN",
                "amount_minor": 2_250_000,
                "lot_no": "LOT-2026-11-014",
                "supplier_code": "SUP-001",
                "currency": "IDR",
            },
            "credit-note:CMP-2026-006",
        )
        assert status == 200 and note["vendor_debit_note_no"] == "VDN-2026-006"
        for _ in range(40):
            if any("vendor-debit-notes" in str(c["path"]) for c in SCM_CALLS):
                break
            time.sleep(0.05)
        vdn = next(c for c in SCM_CALLS if "vendor-debit-notes" in str(c["path"]))
        assert vdn["body"]["lot_no"] == "LOT-2026-11-014"
        assert vdn["body"]["amount_minor"] == 2_497_500

        audit_text = json.dumps(mock_api.STATE["audit"])
        assert token not in audit_text
    finally:
        finance.shutdown()
        scm.shutdown()
        finance.server_close()
        scm.server_close()

    print("TEST DONE")


if __name__ == "__main__":
    main()
