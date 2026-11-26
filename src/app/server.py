"""Mockup order-to-cash: stdlib HTTP server.

# ponytail: state, token, dan antrean callback masih di proses ini;
# jurnal dan audit log juga dicatat ke SQLite lokal untuk dashboard.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import URLError
from urllib.request import Request, urlopen
from urllib.parse import parse_qs, urlparse

from features.dashboard import DASHBOARD_PAGE
from features.dashboard import repository as store
from features.order_to_cash import (
    BusinessRuleError,
    allocate_payment,
    apply_credit_note,
    build_invoice,
    check_credit,
    ppn_minor,
)
from features.vendor_payroll import (
    consignment_recognition,
    po_total,
    reserve_budget,
    three_way_match,
    validate_payroll_total,
)
from shared import journal, migrate
from shared.journal import aging, balance_sheet, close_date, entry as journal_entry, line as journal_line, profit_loss

CRM_CALLBACK_BASE = os.environ.get("CRM_CALLBACK_BASE", "http://127.0.0.1:8081")
SCM_CALLBACK_BASE = os.environ.get("SCM_CALLBACK_BASE", "http://127.0.0.1:8082")
HRM_CALLBACK_BASE = os.environ.get("HRM_CALLBACK_BASE", "http://127.0.0.1:8083")
DEMO_CLIENTS = {"crm-kel7", "hrm-kel12", "scm-kel8", "fin-demo"}
LOCK = threading.Lock()
migrate.up()
TOKENS: dict[str, str] = {}
STATE: dict[str, object] = {
    # ponytail:Exposure lama dari invoice lain dipakai sebagai fixture demo.
    "unpaid_invoice_total_minor": 20_000_000,
    "advances": {},
    "credit_limits": {},
    "invoices": {},
    "credit_notes": {},
    "payments": {},
    "budgets": {"WH-01": 300_000_000, "PRD-01": 200_000_000},
    "budget_reservations": {},
    "purchase_orders": {},
    "goods_receipts": {},
    "vendor_bills": {},
    "material_consumptions": {},
    "production_costs": {},
    "payroll_accruals": {},
    "vendor_debit_notes": {},
    "idempotency": {},
    "audit": [],
    "callbacks": [],
    "journal": [
        journal_entry(
            "2026-01",
            "2026-01-01",
            "saldo awal simulasi",
            [
                journal_line("Kas", debit=200_000_000),
                journal_line("Persediaan", debit=100_000_000),
                journal_line("Ekuitas", credit=300_000_000),
            ],
        )
    ],
    "closed_periods": set(),
    "today": "2026-11-30",
}


def _audit(who: str, what: str, before: object, after: object, request_id: str) -> None:
    with LOCK:
        STATE["audit"].append(
            {
                "who": who,
                "what": what,
                "before": before,
                "after": after,
                "request_id": request_id,
            }
        )
    store.append_audit(who, what, before, after, request_id)


def _journal(period: str, posted_on: str, memo: str, lines: list[dict[str, object]]) -> None:
    entry = journal_entry(period, posted_on, memo, lines)
    with LOCK:
        STATE["journal"].append(entry)
    store.append_journal(entry)


def reopen_period(period: str, approval_ref: str) -> None:
    """Buka kembali periode di luar HTTP; dicatat di audit log."""
    with LOCK:
        STATE["closed_periods"].discard(period)
    _audit(
        "finance-manager",
        "period-reopen",
        {"period": period, "closed": True},
        {"period": period, "closed": False, "approval_ref": approval_ref},
        "manual-reopen",
    )


def _today() -> str:
    return str(STATE["today"])


def _send_callback(
    method: str,
    path: str,
    body: dict[str, object],
    *,
    base: str | None = None,
    partner: str = "CRM",
) -> None:
    url = f"{base or CRM_CALLBACK_BASE}{path}"
    request = Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=2) as response:  # noqa: S310 - alamat lokal demo
            status: int | None = response.status
    except URLError:
        # ponytail: retry antrean belum ada; kegagalan hanya dicatat.
        status = None
    with LOCK:
        STATE["callbacks"].append(
            {"partner": partner, "method": method, "path": path, "body": body, "status": status}
        )


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    # -- transport helpers -------------------------------------------------

    def _send(self, status: int, payload: dict[str, object]) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


    def _send_html(self, html: str) -> None:
        data = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status: int, code: str, message: str, request_id: str) -> None:
        self._send(
            status,
            {"error": {"code": code, "message": message, "request_id": request_id}},
        )

    def _request_id(self) -> str:
        return self.headers.get("X-Request-ID") or uuid.uuid4().hex

    def _body(self, request_id: str) -> dict[str, object] | None:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            value = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._error(400, "INVALID_JSON", "Body bukan JSON valid", request_id)
            return None
        if not isinstance(value, dict):
            self._error(400, "INVALID_JSON", "Body harus objek JSON", request_id)
            return None
        return value

    def _client(self, request_id: str) -> str | None:
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            self._error(401, "UNAUTHORIZED", "Bearer token diperlukan", request_id)
            return None
        client = TOKENS.get(header[7:])
        if client is None:
            self._error(401, "UNAUTHORIZED", "Token tidak dikenal", request_id)
        return client

    def _require(self, body: dict[str, object], fields: tuple[str, ...], request_id: str) -> bool:
        missing = [field for field in fields if field not in body]
        if missing:
            self._error(400, "PAYLOAD_INVALID", f"Kurang field: {', '.join(missing)}", request_id)
            return False
        return True

    def _money(self, body: dict[str, object], field: str, request_id: str) -> int | None:
        value = body.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            self._error(400, "PAYLOAD_INVALID", f"{field} harus integer non-negatif", request_id)
            return None
        return value

    def _check_idempotency(
        self,
        key: str | None,
        path: str,
        body: dict[str, object],
        request_id: str,
    ) -> dict[str, object] | str | None:
        if not key:
            self._error(400, "IDEMPOTENCY_KEY_REQUIRED", "Header wajib", request_id)
            return None
        digest = hashlib.sha256(
            json.dumps({"path": path, "body": body}, sort_keys=True).encode("utf-8")
        ).hexdigest()
        with LOCK:
            hit = STATE["idempotency"].get(key)
            if hit is None:
                return digest
            if hit["digest"] != digest:
                conflict = True
            else:
                return hit["response"]  # type: ignore[return-value]
        if conflict:
            self._error(409, "IDEMPOTENCY_CONFLICT", "Key sama, payload beda", request_id)
            return None
        return digest

    def _store_idempotency(
        self, key: str, digest: str, response: dict[str, object]
    ) -> None:
        with LOCK:
            STATE["idempotency"][key] = {"digest": digest, "response": response}

    # -- endpoints ---------------------------------------------------------

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        request_id = self._request_id()
        if path == "/oauth/token":
            self._token(request_id)
            return

        client = self._client(request_id)
        if client is None:
            return
        body = self._body(request_id)
        if body is None:
            return

        routes = {
            "/v1/credit-checks": self._credit_check,
            "/v1/customer-advances": self._customer_advance,
            "/v1/invoices": self._invoice,
            "/v1/credit-notes": self._credit_note,
            "/v1/payments": self._payment,
            "/v1/budget-reservations": self._budget_reservation,
            "/v1/material-budget-reservations": self._material_budget_reservation,
            "/v1/purchase-orders": self._purchase_order,
            "/v1/goods-receipts": self._goods_receipt,
            "/v1/vendor-bills": self._vendor_bill,
            "/v1/material-consumptions": self._material_consumption,
            "/v1/production-costs": self._production_cost,
            "/v1/payroll-accruals": self._payroll_accrual,
        }
        handler = routes.get(path)
        if handler is not None:
            handler(client, body, request_id)
            return
        match = re.fullmatch(r"/v1/payments/([^/]+)/approve", path)
        if match:
            self._approve(client, match.group(1), body, request_id)
            return
        match = re.fullmatch(r"/v1/periods/([^/]+)/close", path)
        if match:
            self._period_close(client, match.group(1), body, request_id)
            return
        self._error(404, "NOT_FOUND", "Endpoint tidak ada", request_id)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path == "/":
            self._send_html(DASHBOARD_PAGE.read_text(encoding="utf-8"))
            return
        request_id = self._request_id()
        if self._client(request_id) is None:
            return
        match = re.fullmatch(r"/v1/budgets/([^/]+)/remaining", path)
        if match:
            cost_center = match.group(1)
            with LOCK:
                remaining = STATE["budgets"].get(cost_center)
            if remaining is None:
                self._error(404, "COST_CENTER_NOT_FOUND", "Cost center tidak ada", request_id)
                return
            self._send(200, {"cost_center": cost_center, "remaining_minor": remaining})
            return
        match = re.fullmatch(r"/v1/payroll-accruals/([^/]+)", path)
        if match:
            run_id = match.group(1)
            with LOCK:
                accrual = STATE["payroll_accruals"].get(run_id)
            if accrual is None:
                self._error(404, "ACCRUAL_NOT_FOUND", "Accrual tidak ada", request_id)
                return
            self._send(
                200,
                {
                    "run_id": run_id,
                    "status": accrual["status"],
                    "total_minor": accrual["total_minor"],
                },
            )
            return
        if path == "/v1/reports/budget":
            with LOCK:
                budgets = dict(STATE["budgets"])
            self._send(200, {"budgets": budgets})
            return
        if path == "/v1/reports/profit-loss":
            period = query.get("period", [_today()[:7]])[0]
            with LOCK:
                entries = list(STATE["journal"])
            self._send(200, profit_loss(entries, period))
            return
        if path == "/v1/reports/balance-sheet":
            as_of = query.get("as_of", [_today()])[0]
            with LOCK:
                entries = list(STATE["journal"])
            self._send(200, balance_sheet(entries, as_of))
            return
        if path == "/v1/reports/aging":
            as_of = query.get("as_of", [_today()])[0]
            with LOCK:
                invoices = dict(STATE["invoices"])
            self._send(200, aging(invoices, as_of))
            return
        if path == "/v1/dashboard":
            period = query.get("period", [None])[0]
            as_of = query.get("as_of", [_today()])[0]
            try:
                limit = max(1, min(int(query.get("limit", ["50"])[0]), 200))
            except ValueError:
                limit = 50
            self._send(200, store.snapshot(period=period, as_of=as_of, limit=limit))
            return
        self._error(404, "NOT_FOUND", "Endpoint tidak ada", request_id)

    def _token(self, request_id: str) -> None:
        body = self._body(request_id)
        if body is None or not self._require(body, ("client_id", "client_secret"), request_id):
            return
        client = str(body["client_id"])
        if client not in DEMO_CLIENTS:
            self._error(401, "UNAUTHORIZED", "Client demo tidak dikenal", request_id)
            return
        token = f"demo-{client}"
        with LOCK:
            TOKENS[token] = client
        self._send(200, {"access_token": token, "token_type": "Bearer", "expires_in": 3600})

    def _credit_check(
        self, client: str, body: dict[str, object], request_id: str
    ) -> None:
        if not self._require(
            body,
            ("sales_order_id", "customer_id", "credit_limit_minor", "order_amount_minor"),
            request_id,
        ):
            return
        limit = self._money(body, "credit_limit_minor", request_id)
        amount = self._money(body, "order_amount_minor", request_id)
        if limit is None or amount is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(key, "/v1/credit-checks", body, request_id)
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        try:
            result = check_credit(STATE["unpaid_invoice_total_minor"], amount, limit)
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        with LOCK:
            STATE["credit_limits"][str(body["customer_id"])] = limit
        response = {**result, "request_id": request_id}
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "credit-check", {}, result, request_id)
        self._send(200, response)

    def _customer_advance(
        self, client: str, body: dict[str, object], request_id: str
    ) -> None:
        if not self._require(
            body, ("sales_order_id", "amount_minor", "currency"), request_id
        ):
            return
        if body["currency"] != "IDR":
            self._error(400, "PAYLOAD_INVALID", "currency harus IDR", request_id)
            return
        amount = self._money(body, "amount_minor", request_id)
        if amount is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(
            key, "/v1/customer-advances", body, request_id
        )
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        sales_order_id = str(body["sales_order_id"])
        advance_id = f"ADV-{sales_order_id.split('SO-')[-1]}"
        with LOCK:
            STATE["advances"][sales_order_id] = {"advance_id": advance_id, "amount_minor": amount}
        response: dict[str, object] = {
            "advance_id": advance_id,
            "amount_minor": amount,
            "currency": "IDR",
            "status": "RECEIVED",
            "request_id": request_id,
        }
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _journal(
            _today()[:7],
            _today(),
            "DP diterima",
            [
                journal_line("Kas", debit=amount),
                journal_line("CustomerAdvance", credit=amount),
            ],
        )
        _audit(client, "customer-advance", {}, response, request_id)
        self._send(200, response)

    def _invoice(self, client: str, body: dict[str, object], request_id: str) -> None:
        if not self._require(
            body,
            ("sales_order_id", "customer_id", "order_amount_minor", "shipped_at"),
            request_id,
        ):
            return
        if body.get("status") != "SHIPPED":
            self._error(422, "ORDER_NOT_SHIPPED", "Invoice hanya saat SHIPPED", request_id)
            return
        amount = self._money(body, "order_amount_minor", request_id)
        if amount is None:
            return
        term = body.get("term_days", 30)
        if not isinstance(term, int) or isinstance(term, bool):
            self._error(400, "PAYLOAD_INVALID", "term_days harus integer", request_id)
            return
        shipped_on = str(body["shipped_at"])[:10]
        if not self._assert_open(shipped_on[:7], request_id):
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(key, "/v1/invoices", body, request_id)
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        with LOCK:
            limit = STATE["credit_limits"].get(str(body["customer_id"]))
        if limit is None:
            self._error(422, "CREDIT_LIMIT_UNKNOWN", "Belum ada credit check untuk customer", request_id)
            return
        try:
            check_credit(STATE["unpaid_invoice_total_minor"], amount, int(limit))
            calc = build_invoice(
                amount, str(body["shipped_at"]), term, self._advance_for(str(body["sales_order_id"]))
            )
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        invoice_no = f"INV-{str(body['sales_order_id']).split('SO-')[-1]}"
        with LOCK:
            STATE["invoices"][invoice_no] = {
                "internal_status": "ISSUED",
                "sales_order_id": body["sales_order_id"],
                "period": shipped_on[:7],
                **calc,
            }
        _journal(
            shipped_on[:7],
            shipped_on,
            "invoice penjualan",
            [
                journal_line("Piutang", debit=int(calc["total_minor"])),
                journal_line("Pendapatan", credit=int(calc["subtotal_minor"])),
                journal_line("PPN Keluar", credit=int(calc["ppn_minor"])),
            ],
        )
        applied = int(calc["advance_applied_minor"])
        if applied:
            _journal(
                shipped_on[:7],
                shipped_on,
                "DP dipotong",
                [
                    journal_line("CustomerAdvance", debit=applied),
                    journal_line("Piutang", credit=applied),
                ],
            )
        with LOCK:
            production = STATE["production_costs"].get(str(body["sales_order_id"]))
        if production is not None:
            cost_minor = int(production["amount_minor"])
            _journal(
                shipped_on[:7],
                shipped_on,
                "HPP",
                [
                    journal_line("HPP", debit=cost_minor),
                    journal_line("Persediaan", credit=cost_minor),
                ],
            )
        response = {"invoice_no": invoice_no, "status": "UNPAID", **calc, "request_id": request_id}
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "invoice", {}, {"invoice_no": invoice_no, **calc}, request_id)
        self._send(200, response)

    def _advance_for(self, sales_order_id: str) -> int:
        with LOCK:
            advance = STATE["advances"].get(sales_order_id) or {}
        return int(advance.get("amount_minor", 0))

    def _credit_note(self, client: str, body: dict[str, object], request_id: str) -> None:
        if not self._require(
            body, ("complaint_id", "invoice_no", "amount_minor", "currency"), request_id
        ):
            return
        if body["currency"] != "IDR":
            self._error(400, "PAYLOAD_INVALID", "currency harus IDR", request_id)
            return
        amount = self._money(body, "amount_minor", request_id)
        if amount is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(key, "/v1/credit-notes", body, request_id)
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        invoice_no = str(body["invoice_no"])
        with LOCK:
            invoice = STATE["invoices"].get(invoice_no)
        if invoice is None:
            self._error(404, "INVOICE_NOT_FOUND", "Invoice tidak ada", request_id)
            return
        if not self._assert_open(str(invoice["period"]), request_id):
            return
        try:
            calc = apply_credit_note(int(invoice["receivable_minor"]), amount)
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        note_no = f"CN-{str(body['complaint_id']).split('CMP-')[-1]}"
        with LOCK:
            invoice["receivable_minor"] = calc["receivable_minor"]
            STATE["credit_notes"][note_no] = {"invoice_no": invoice_no, **calc}
        response = {"credit_note_no": note_no, **calc, "request_id": request_id}
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _journal(
            str(invoice["period"]),
            _today(),
            "credit note",
            [
                journal_line("Retur Penjualan", debit=int(calc["amount_minor"])),
                journal_line("PPN Keluar", debit=int(calc["ppn_minor"])),
                journal_line("Piutang", credit=int(calc["total_minor"])),
            ],
        )
        _audit(client, "credit-note", {}, {"credit_note_no": note_no, **calc}, request_id)
        if body.get("supplier_code") and body.get("lot_no"):
            debit_note_no = f"VDN-{str(body['complaint_id']).split('CMP-')[-1]}"
            with LOCK:
                STATE["vendor_debit_notes"][debit_note_no] = {
                    "lot_no": body["lot_no"],
                    "supplier_code": body["supplier_code"],
                    "amount_minor": calc["total_minor"],
                    "currency": "IDR",
                }
            response["vendor_debit_note_no"] = debit_note_no
            _send_callback(
                "POST",
                f"/api/v1/external/vendor-debit-notes/{debit_note_no}",
                {
                    "lot_no": body["lot_no"],
                    "supplier_code": body["supplier_code"],
                    "amount_minor": calc["total_minor"],
                    "currency": "IDR",
                },
                base=SCM_CALLBACK_BASE,
                partner="SCM",
            )
        self._send(200, response)

    def _payment(self, client: str, body: dict[str, object], request_id: str) -> None:
        if not self._require(
            body, ("reference_type", "reference_id", "amount_minor", "currency"), request_id
        ):
            return
        reference_type = str(body["reference_type"])
        if reference_type not in {"INVOICE", "VENDOR_BILL", "PAYROLL"}:
            self._error(422, "UNSUPPORTED_REFERENCE", "Jenis referensi tidak didukung", request_id)
            return
        if body["currency"] != "IDR":
            self._error(400, "PAYLOAD_INVALID", "currency harus IDR", request_id)
            return
        amount = self._money(body, "amount_minor", request_id)
        if amount is None:
            return
        expected_key = f"payment:{reference_type}:{body['reference_id']}"
        if self.headers.get("Idempotency-Key") != expected_key:
            self._error(400, "IDEMPOTENCY_KEY_INVALID", "Key tidak sesuai referensi", request_id)
            return
        key = expected_key
        cached_or_digest = self._check_idempotency(key, "/v1/payments", body, request_id)
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        reference_id = str(body["reference_id"])
        collections = {
            "INVOICE": ("invoices", "receivable_minor"),
            "VENDOR_BILL": ("vendor_bills", "payable_minor"),
            "PAYROLL": ("payroll_accruals", "total_minor"),
        }
        collection, field = collections[reference_type]
        with LOCK:
            target = STATE[collection].get(reference_id)
        if target is None:
            self._error(404, "REFERENCE_NOT_FOUND", "Referensi pembayaran tidak ada", request_id)
            return
        try:
            allocate_payment(int(target[field]), amount)
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        suffix = reference_id.split("-", 1)[1] if "-" in reference_id else reference_id
        payment_id = f"PAY-{suffix}"
        with LOCK:
            STATE["payments"][payment_id] = {
                "reference_type": reference_type,
                "reference_id": reference_id,
                "amount_minor": amount,
                "status": "PENDING_APPROVAL",
            }
        response: dict[str, object] = {
            "payment_id": payment_id,
            "status": "PENDING_APPROVAL",
            "amount_minor": amount,
            "request_id": request_id,
        }
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "payment", {}, response, request_id)
        self._send(200, response)

    def _approve(
        self, client: str, payment_id: str, body: dict[str, object], request_id: str
    ) -> None:
        expected_key = f"payment-approve:{payment_id}"
        if self.headers.get("Idempotency-Key") != expected_key:
            self._error(400, "IDEMPOTENCY_KEY_INVALID", "Key tidak sesuai payment", request_id)
            return
        key = expected_key
        cached_or_digest = self._check_idempotency(
            key, f"/v1/payments/{payment_id}/approve", body, request_id
        )
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        with LOCK:
            payment = STATE["payments"].get(payment_id)
        if payment is None:
            self._error(404, "PAYMENT_NOT_FOUND", "Payment tidak ada", request_id)
            return
        if payment["status"] == "PAID":
            self._error(422, "PAYMENT_ALREADY_PAID", "Payment sudah lunas", request_id)
            return
        reference_type = str(payment["reference_type"])
        reference_id = str(payment["reference_id"])
        sales_order_id = ""
        with LOCK:
            payment["status"] = "PAID"
            if reference_type == "INVOICE":
                invoice = STATE["invoices"].get(reference_id)
                if invoice is not None:
                    invoice["internal_status"] = "PAID"
                    sales_order_id = str(invoice["sales_order_id"])
            elif reference_type == "VENDOR_BILL":
                bill = STATE["vendor_bills"].get(reference_id)
                if bill is not None:
                    bill["status"] = "PAID"
            elif reference_type == "PAYROLL":
                accrual = STATE["payroll_accruals"].get(reference_id)
                if accrual is not None:
                    accrual["status"] = "PAID"
        _audit(
            client,
            "payment-approve",
            {"status": "PENDING_APPROVAL"},
            {"status": "PAID", "reference_type": reference_type},
            request_id,
        )
        if reference_type == "INVOICE":
            _send_callback(
                "POST",
                f"/api/v1/external/invoices/{reference_id}/payment-callback",
                {"payment_status": "PAID", "invoice_no": reference_id},
            )
            if sales_order_id:
                _send_callback(
                    "PATCH", f"/sales-orders/{sales_order_id}/status", {"status": "COMPLETED"}
                )
        elif reference_type == "VENDOR_BILL":
            _send_callback(
                "POST",
                f"/api/v1/external/vendor-bills/{reference_id}/status",
                {"payment_status": "PAID", "bill_no": reference_id},
                base=SCM_CALLBACK_BASE,
                partner="SCM",
            )
        elif reference_type == "PAYROLL":
            _send_callback(
                "POST",
                f"/api/v1/external/payroll/{reference_id}/payment-callback",
                {"payment_status": "PAID", "batch_code": reference_id},
                base=HRM_CALLBACK_BASE,
                partner="HRM",
            )
        paid = int(payment["amount_minor"])
        if reference_type == "INVOICE":
            payment_lines = [
                journal_line("Kas", debit=paid),
                journal_line("Piutang", credit=paid),
            ]
        elif reference_type == "VENDOR_BILL":
            payment_lines = [
                journal_line("Utang Usaha", debit=paid),
                journal_line("Kas", credit=paid),
            ]
        else:
            payment_lines = [
                journal_line("Utang Gaji", debit=paid),
                journal_line("Kas", credit=paid),
            ]
        _journal(_today()[:7], _today(), f"pembayaran {reference_type}", payment_lines)
        response: dict[str, object] = {
            "payment_id": payment_id,
            "status": "PAID",
            "payment_status": "PAID",
            "request_id": request_id,
        }
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        self._send(200, response)


    # -- vendor and payroll helpers ---------------------------------------

    def _assert_open(self, period: str, request_id: str) -> bool:
        with LOCK:
            closed = period in STATE["closed_periods"]
        if closed:
            self._error(422, "PERIOD_CLOSED", f"Periode {period} sudah ditutup", request_id)
            return False
        return True

    def _items(self, body: dict[str, object], request_id: str) -> list[dict[str, object]] | None:
        items = body.get("items")
        if not isinstance(items, list):
            self._error(400, "PAYLOAD_INVALID", "items harus array", request_id)
            return None
        return items

    def _budget_remaining(self, cost_center: str) -> int | None:
        with LOCK:
            value = STATE["budgets"].get(cost_center)
        return None if value is None else int(value)

    def _release_matching(self, **criteria: object) -> None:
        with LOCK:
            for reservation in STATE["budget_reservations"].values():
                if not reservation.get("released") and all(
                    reservation.get(key) == value for key, value in criteria.items()
                ):
                    reservation["released"] = True
                    return

    def _gr_for(self, po_code: str) -> dict[str, object] | None:
        with LOCK:
            for receipt in STATE["goods_receipts"].values():
                if receipt.get("po_code") == po_code:
                    return receipt
        return None

    def _budget_reservation(
        self, client: str, body: dict[str, object], request_id: str
    ) -> None:
        required = (
            "manpower_request_id",
            "cost_center",
            "period",
            "headcount",
            "estimated_salary_minor",
            "currency",
        )
        if not self._require(body, required, request_id):
            return
        if body["currency"] != "IDR":
            self._error(400, "PAYLOAD_INVALID", "currency harus IDR", request_id)
            return
        headcount = self._money(body, "headcount", request_id)
        salary = self._money(body, "estimated_salary_minor", request_id)
        if headcount is None or salary is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(
            key, "/v1/budget-reservations", body, request_id
        )
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        cost_center = str(body["cost_center"])
        remaining = self._budget_remaining(cost_center)
        if remaining is None:
            self._error(404, "COST_CENTER_NOT_FOUND", "Cost center tidak ada", request_id)
            return
        amount = headcount * salary
        try:
            status, new_remaining = reserve_budget(remaining, amount, 100_000_000)
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        reservation_id = f"FIN-BGT-{str(body['manpower_request_id']).split('-')[-1]}"
        with LOCK:
            STATE["budget_reservations"][reservation_id] = {
                "cost_center": cost_center,
                "period": body["period"],
                "amount_minor": amount,
                "status": status,
                "released": False,
            }
            STATE["budgets"][cost_center] = new_remaining
        response: dict[str, object] = {
            "reservation_id": reservation_id,
            "status": status,
            "remaining_minor": new_remaining,
            "request_id": request_id,
        }
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "budget-reservation", {}, response, request_id)
        self._send(200, response)

    def _material_budget_reservation(
        self, client: str, body: dict[str, object], request_id: str
    ) -> None:
        if not self._require(
            body, ("po_code", "cost_center", "period", "amount_minor", "currency"), request_id
        ):
            return
        if body["currency"] != "IDR":
            self._error(400, "PAYLOAD_INVALID", "currency harus IDR", request_id)
            return
        amount = self._money(body, "amount_minor", request_id)
        if amount is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(
            key, "/v1/material-budget-reservations", body, request_id
        )
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        cost_center = str(body["cost_center"])
        remaining = self._budget_remaining(cost_center)
        if remaining is None:
            self._error(404, "COST_CENTER_NOT_FOUND", "Cost center tidak ada", request_id)
            return
        try:
            status, new_remaining = reserve_budget(remaining, amount, 250_000_000)
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        po_code = str(body["po_code"])
        reservation_id = f"FIN-MB-{po_code.split('-')[-1]}"
        with LOCK:
            STATE["budget_reservations"][reservation_id] = {
                "po_code": po_code,
                "cost_center": cost_center,
                "period": body["period"],
                "amount_minor": amount,
                "status": status,
                "released": False,
            }
            STATE["budgets"][cost_center] = new_remaining
        response: dict[str, object] = {
            "reservation_id": reservation_id,
            "status": status,
            "remaining_minor": new_remaining,
            "request_id": request_id,
        }
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "material-budget-reservation", {}, response, request_id)
        self._send(200, response)

    def _purchase_order(self, client: str, body: dict[str, object], request_id: str) -> None:
        if not self._require(
            body, ("po_code", "supplier_code", "items", "currency"), request_id
        ):
            return
        items = self._items(body, request_id)
        if items is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(key, "/v1/purchase-orders", body, request_id)
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        po_code = str(body["po_code"])
        total = po_total(items)
        with LOCK:
            STATE["purchase_orders"][po_code] = {
                "supplier_code": body["supplier_code"],
                "items": items,
                "total_minor": total,
            }
        response = {"po_code": po_code, "total_minor": total, "status": "RECEIVED", "request_id": request_id}
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "purchase-order", {}, response, request_id)
        self._send(200, response)

    def _goods_receipt(self, client: str, body: dict[str, object], request_id: str) -> None:
        if not self._require(
            body, ("gr_code", "po_code", "items", "ownership", "currency"), request_id
        ):
            return
        if body["ownership"] not in {"BUYER", "SUPPLIER"}:
            self._error(400, "PAYLOAD_INVALID", "ownership tidak dikenal", request_id)
            return
        items = self._items(body, request_id)
        if items is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(key, "/v1/goods-receipts", body, request_id)
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        po_code = str(body["po_code"])
        with LOCK:
            if po_code not in STATE["purchase_orders"]:
                self._error(404, "PO_NOT_FOUND", "PO tidak ada", request_id)
                return
            gr_code = str(body["gr_code"])
            STATE["goods_receipts"][gr_code] = {
                "po_code": po_code,
                "items": items,
                "ownership": body["ownership"],
            }
        response = {"gr_code": gr_code, "status": "RECEIVED", "ownership": body["ownership"], "request_id": request_id}
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "goods-receipt", {}, response, request_id)
        self._send(200, response)

    def _vendor_bill(self, client: str, body: dict[str, object], request_id: str) -> None:
        if not self._require(
            body, ("supplier_invoice_no", "po_code", "items", "currency"), request_id
        ):
            return
        items = self._items(body, request_id)
        if items is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(key, "/v1/vendor-bills", body, request_id)
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        if not self._assert_open(_today()[:7], request_id):
            return
        po_code = str(body["po_code"])
        with LOCK:
            order = STATE["purchase_orders"].get(po_code)
        receipt = self._gr_for(po_code)
        if order is None or receipt is None:
            self._error(404, "PO_OR_GR_NOT_FOUND", "PO atau GR tidak ada", request_id)
            return
        if receipt["ownership"] == "SUPPLIER":
            self._error(422, "CONSIGNMENT_REQUIRES_CONSUMPTION", "Konsinyasi baru diakui saat konsumsi", request_id)
            return
        try:
            subtotal = three_way_match(order["items"], receipt["items"], items)
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        tax = ppn_minor(subtotal)
        bill_no = str(body["supplier_invoice_no"])
        with LOCK:
            STATE["vendor_bills"][bill_no] = {
                "status": "MATCHED",
                "payable_minor": subtotal + tax,
            }
        self._release_matching(po_code=po_code)
        _journal(
            _today()[:7],
            _today(),
            "vendor bill match",
            [
                journal_line("Persediaan", debit=subtotal),
                journal_line("PPN Masukan", debit=tax),
                journal_line("Utang Usaha", credit=subtotal + tax),
            ],
        )
        response = {
            "bill_no": bill_no,
            "status": "MATCHED",
            "subtotal_minor": subtotal,
            "ppn_minor": tax,
            "payable_minor": subtotal + tax,
            "budget_released_minor": subtotal,
            "request_id": request_id,
        }
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "vendor-bill", {}, response, request_id)
        self._send(200, response)

    def _material_consumption(
        self, client: str, body: dict[str, object], request_id: str
    ) -> None:
        required = (
            "consumption_id",
            "po_code",
            "gr_code",
            "item_code",
            "qty",
            "unit_price_minor",
            "currency",
        )
        if not self._require(body, required, request_id):
            return
        if body["currency"] != "IDR":
            self._error(400, "PAYLOAD_INVALID", "currency harus IDR", request_id)
            return
        qty = self._money(body, "qty", request_id)
        price = self._money(body, "unit_price_minor", request_id)
        if qty is None or price is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(
            key, "/v1/material-consumptions", body, request_id
        )
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        po_code = str(body["po_code"])
        with LOCK:
            order = STATE["purchase_orders"].get(po_code)
            receipt = STATE["goods_receipts"].get(str(body["gr_code"]))
        if order is None or receipt is None:
            self._error(404, "PO_OR_GR_NOT_FOUND", "PO atau GR tidak ada", request_id)
            return
        if receipt["ownership"] != "SUPPLIER":
            self._error(422, "NOT_CONSIGNMENT", "GR bukan konsinyasi", request_id)
            return
        if not self._assert_open(_today()[:7], request_id):
            return
        try:
            calc = consignment_recognition(
                order["items"], receipt["items"], str(body["item_code"]), qty, price
            )
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        consumption_id = str(body["consumption_id"])
        with LOCK:
            STATE["material_consumptions"][consumption_id] = {
                "po_code": po_code,
                "status": "RECOGNIZED",
                **calc,
            }
        self._release_matching(po_code=po_code)
        _journal(
            _today()[:7],
            _today(),
            "konsumsi konsinyasi",
            [
                journal_line("HPP", debit=int(calc["amount_minor"])),
                journal_line("PPN Masukan", debit=int(calc["ppn_minor"])),
                journal_line("Utang Usaha", credit=int(calc["payable_minor"])),
            ],
        )
        response = {"consumption_id": consumption_id, "status": "RECOGNIZED", **calc, "request_id": request_id}
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "material-consumption", {}, response, request_id)
        self._send(200, response)

    def _production_cost(self, client: str, body: dict[str, object], request_id: str) -> None:
        if not self._require(body, ("order_code", "amount_minor", "currency"), request_id):
            return
        amount = self._money(body, "amount_minor", request_id)
        if amount is None:
            return
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(key, "/v1/production-costs", body, request_id)
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        order_code = str(body["order_code"])
        with LOCK:
            STATE["production_costs"][order_code] = {"amount_minor": amount}
        response = {"order_code": order_code, "amount_minor": amount, "status": "RECORDED", "request_id": request_id}
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "production-cost", {}, response, request_id)
        self._send(200, response)

    def _payroll_accrual(self, client: str, body: dict[str, object], request_id: str) -> None:
        if not self._require(
            body, ("payroll_run_id", "period", "total_minor", "lines", "currency"), request_id
        ):
            return
        if body["currency"] != "IDR":
            self._error(400, "PAYLOAD_INVALID", "currency harus IDR", request_id)
            return
        total = self._money(body, "total_minor", request_id)
        lines = body["lines"]
        if total is None:
            return
        if not isinstance(lines, list):
            self._error(400, "PAYLOAD_INVALID", "lines harus array", request_id)
            return
        run_id = str(body["payroll_run_id"])
        period = str(body["period"])
        key = self.headers.get("Idempotency-Key")
        cached_or_digest = self._check_idempotency(
            key, "/v1/payroll-accruals", body, request_id
        )
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        if not self._assert_open(period, request_id):
            return
        try:
            validate_payroll_total(lines, total)
        except BusinessRuleError as exc:
            self._error(422, exc.code, exc.message, request_id)
            return
        with LOCK:
            STATE["payroll_accruals"][run_id] = {
                "status": "POSTED",
                "total_minor": total,
                "period": period,
                "currency": "IDR",
            }
        if lines and isinstance(lines[0], dict):
            self._release_matching(cost_center=lines[0].get("cost_center"), period=period)
        _journal(
            period,
            f"{period}-30",
            "accrual gaji",
            [
                journal_line("Beban Gaji", debit=total),
                journal_line("Utang Gaji", credit=total),
            ],
        )
        response = {"run_id": run_id, "status": "POSTED", "total_minor": total, "request_id": request_id}
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "payroll-accrual", {}, response, request_id)
        self._send(200, response)

    def _period_close(
        self, client: str, period: str, body: dict[str, object], request_id: str
    ) -> None:
        expected_key = f"period-close:{period}"
        if self.headers.get("Idempotency-Key") != expected_key:
            self._error(400, "IDEMPOTENCY_KEY_INVALID", "Key tidak sesuai periode", request_id)
            return
        key = expected_key
        cached_or_digest = self._check_idempotency(
            key, f"/v1/periods/{period}/close", body, request_id
        )
        if cached_or_digest is None:
            return
        if isinstance(cached_or_digest, dict):
            self._send(200, cached_or_digest)
            return
        with LOCK:
            STATE["closed_periods"].add(period)
        response: dict[str, object] = {
            "period": period,
            "status": "CLOSED",
            "closed_at": close_date(period),
            "request_id": request_id,
        }
        self._store_idempotency(key, cached_or_digest, response)  # type: ignore[arg-type]
        _audit(client, "period-close", {}, {"period": period, "closed_at": close_date(period)}, request_id)
        self._send(200, response)

def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"mock finance API on 127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
