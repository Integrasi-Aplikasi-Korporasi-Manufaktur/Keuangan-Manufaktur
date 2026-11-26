"""Satu jalankan-check untuk slice order-to-cash.

Menjalankan mock Keuangan dan stub CRM di thread lokal, lalu memverifikasi angka
skenario kanonik HASIL-DISKUSI-FINAL.md §6 langkah 1-3, 7-8, dan 11.
"""

from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ["CRM_CALLBACK_BASE"] = "http://127.0.0.1:8081"

from keuangan_manufaktur import mock_api  # noqa: E402

CRM_CALLS: list[dict[str, object]] = []


class CRMHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _record(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        CRM_CALLS.append(
            {
                "method": self.command,
                "path": self.path,
                "body": json.loads(raw or b"{}"),
            }
        )
        data = b'{"ok":true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = _record
    do_PATCH = _record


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
    crm = ThreadingHTTPServer(("127.0.0.1", 8081), CRMHandler)
    for server in (finance, crm):
        threading.Thread(target=server.serve_forever, daemon=True).start()

    try:
        base = "http://127.0.0.1:8080"
        status, token_body = call(
            "POST", f"{base}/oauth/token", {"client_id": "crm-kel7", "client_secret": "demo"}
        )
        assert status == 200
        token = str(token_body["access_token"])
        auth = {
            "Authorization": f"Bearer {token}",
            "X-Request-ID": "req-order-to-cash-0042",
        }

        def post(path: str, body: dict[str, object], key: str) -> tuple[int, dict[str, object]]:
            return call("POST", f"{base}{path}", body, {**auth, "Idempotency-Key": key})

        # 1. Cek kredit: exposure lama 20jt + SO 90jt, limit 150jt.
        status, result = post(
            "/v1/credit-checks",
            {
                "sales_order_id": "SO-2026-0042",
                "customer_id": "CUST-BM-001",
                "credit_limit_minor": 150_000_000,
                "order_amount_minor": 90_000_000,
            },
            "credit-check:SO-2026-0042",
        )
        assert status == 200 and result["exposure_minor"] == 110_000_000
        assert result["remaining_limit_minor"] == 40_000_000

        # 2. DP 30% sebagai liabilitas.
        status, result = post(
            "/v1/customer-advances",
            {
                "sales_order_id": "SO-2026-0042",
                "amount_minor": 27_000_000,
                "currency": "IDR",
            },
            "customer-advance:SO-2026-0042",
        )
        assert status == 200 and result["advance_id"] == "ADV-2026-0042"

        # 3. Invoice saat SHIPPED, DP dipotong, jatuh tempo 30 hari.
        invoice_body = {
            "sales_order_id": "SO-2026-0042",
            "customer_id": "CUST-BM-001",
            "order_amount_minor": 90_000_000,
            "shipped_at": "2026-11-19T00:00:00Z",
            "term_days": 30,
            "status": "SHIPPED",
        }
        status, invoice = post("/v1/invoices", invoice_body, "invoice:SO-2026-0042")
        assert status == 200
        assert invoice["invoice_no"] == "INV-2026-0042"
        assert invoice["ppn_minor"] == 9_900_000
        assert invoice["total_minor"] == 99_900_000
        assert invoice["advance_applied_minor"] == 27_000_000
        assert invoice["receivable_minor"] == 72_900_000
        assert invoice["due_date"] == "2026-12-19"

        # 4. Idempotensi: key sama + payload sama -> response lama; payload beda -> 409.
        status, replay = post("/v1/invoices", invoice_body, "invoice:SO-2026-0042")
        assert status == 200 and replay == invoice
        changed = {**invoice_body, "order_amount_minor": 1}
        status, conflict = post("/v1/invoices", changed, "invoice:SO-2026-0042")
        assert status == 409 and conflict["error"]["code"] == "IDEMPOTENCY_CONFLICT"

        # 5. Credit note akibat komplain kualitas.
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
        assert status == 200 and note["ppn_minor"] == 247_500
        assert note["receivable_minor"] == 70_402_500

        # 6. Maker membuat pembayaran, checker menyetujui.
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
        assert status == 200 and payment["status"] == "PENDING_APPROVAL"
        payment_id = str(payment["payment_id"])
        status, approved = post(
            f"/v1/payments/{payment_id}/approve", {}, f"payment-approve:{payment_id}"
        )
        assert status == 200 and approved["payment_status"] == "PAID"

        # 7. Callback CRM: PaymentStatus PAID dan SO COMPLETED.
        for _ in range(40):
            if len(CRM_CALLS) >= 2:
                break
            time.sleep(0.05)
        assert len(CRM_CALLS) == 2
        callback = next(c for c in CRM_CALLS if "payment-callback" in str(c["path"]))
        so_update = next(c for c in CRM_CALLS if "sales-orders" in str(c["path"]))
        assert callback["body"]["payment_status"] == "PAID"
        assert so_update["body"]["status"] == "COMPLETED"

        # 8. Audit log tidak menyimpan token.
        audit_text = json.dumps(mock_api.STATE["audit"])
        assert token not in audit_text
        assert any(event["what"] == "payment-approve" for event in mock_api.STATE["audit"])

        # 9. Uji negatif: exposure melewati limit saat cek kredit.
        status, rejected = post(
            "/v1/credit-checks",
            {
                "sales_order_id": "SO-LIMIT-FAIL",
                "customer_id": "CUST-BM-001",
                "credit_limit_minor": 150_000_000,
                "order_amount_minor": 200_000_000,
            },
            "credit-check:SO-LIMIT-FAIL",
        )
        assert status == 422 and rejected["error"]["code"] == "CREDIT_LIMIT_EXCEEDED"
    finally:
        finance.shutdown()
        crm.shutdown()
        finance.server_close()
        crm.server_close()

    print("TEST DONE")


if __name__ == "__main__":
    main()
