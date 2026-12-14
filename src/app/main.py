"""Komposisi aplikasi FastAPI. Endpoint domain menyusul per fitur."""

from __future__ import annotations

import os
from pathlib import Path


def _load_env_file() -> None:
    """Isi environment dari .env saat app dijalankan di host; nilai yang sudah ada tidak ditimpa."""
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip().strip('"').strip("'")


_load_env_file()

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text

from features.approval.api import router as approval_router
from features.budget.api import router as budget_router
from features.dashboard.api import router as dashboard_router
from features.integration.api import router as integration_router
from features.ledger.api import router as ledger_router
from features.vendor_payroll.api import router as vendor_router
from features.order_to_cash import callbacks
from features.order_to_cash.api import router as invoice_router
from shared import auth, errors
from shared.db import engine
from shared.errors import ApiError

WEB_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"

app = FastAPI(title="Keuangan Manufaktur", version="0.1.0")
errors.install(app)
app.include_router(dashboard_router)
app.include_router(approval_router)
app.include_router(integration_router)
app.include_router(invoice_router)
app.include_router(ledger_router)
app.include_router(budget_router)
app.include_router(vendor_router)
callbacks.start_worker()

IDEMPOTENT_PATHS = {
    "/v1/budget-reservations",
    "/v1/credit-notes",
    "/v1/customer-advance-refunds",
    "/v1/customer-advances",
    "/v1/goods-receipts",
    "/v1/invoices",
    "/v1/material-budget-reservations",
    "/v1/material-consumptions",
    "/v1/payments",
    "/v1/payments/{payment_id}/approve",
    "/v1/payroll-accruals",
    "/v1/production-costs",
    "/v1/purchase-orders",
    "/v1/vendor-bills",
    "/v1/vendor-debit-notes",
}


def custom_openapi() -> dict:
    """Selaraskan skema dengan runtime: validasi payload = 400, key wajib di header."""
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
    schema.setdefault("components", {}).setdefault("securitySchemes", {})[
        "OAuth2ClientCredentials"
    ] = {
        "type": "oauth2",
        "flows": {
            "clientCredentials": {
                "tokenUrl": "/oauth/token",
                "scopes": {
                    "dashboard:read": "Baca dashboard dan antrean persetujuan",
                    "ar:write": "Tulis invoice, credit note, dan pembayaran (CRM)",
                    "ap:write": "Tulis vendor bill dan procurement (SCM)",
                    "payroll:write": "Tulis payroll accrual (HRM)",
                    "internal:write": "Operasi internal Keuangan (checker)",
                },
            }
        },
    }
    for path, operations in schema["paths"].items():
        if path.startswith("/v1/") and path != "/v1/approvals/stream":
            for operation in operations.values():
                operation["security"] = [{"OAuth2ClientCredentials": []}]
    for path, operations in schema["paths"].items():
        for operation in operations.values():
            responses = operation.get("responses", {})
            if responses.get("422", {}).get("description") == "Validation Error":
                responses.pop("422")
            if operation.get("requestBody") or operation.get("parameters"):
                responses.setdefault(
                    "400", {"description": "Header Idempotency-Key tidak ada atau payload tidak valid"}
                )
            if path in IDEMPOTENT_PATHS:
                for parameter in operation.get("parameters", []):
                    if parameter.get("name") == "Idempotency-Key":
                        parameter["required"] = True
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi


class TokenRequest(BaseModel):
    client_id: str
    client_secret: str
    grant_type: str


@app.get("/healthz", responses={503: {"description": "PostgreSQL tidak dapat dijangkau"}})
def healthz() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # health check harus menjawab walau database mati
        raise ApiError(503, "DATABASE_UNAVAILABLE", "PostgreSQL tidak dapat dijangkau") from exc
    return {"status": "ok", "database": "ok"}


@app.post(
    "/oauth/token",
    responses={
        400: {"description": "grant_type tidak didukung"},
        401: {"description": "Client atau secret salah"},
    },
)
def token(body: TokenRequest) -> dict[str, object]:
    if body.grant_type != "client_credentials":
        raise ApiError(400, "PAYLOAD_INVALID", "grant_type harus client_credentials")
    return auth.issue_token(body.client_id, body.client_secret)


@app.api_route(
    "/{path:path}",
    methods=["POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
def api_method_not_allowed(path: str) -> None:
    naked = path.rstrip("/")
    if naked in ("v1", "oauth") or path.startswith(("v1/", "oauth/")):
        raise ApiError(405, "METHOD_NOT_ALLOWED", "Method tidak didukung untuk endpoint ini")
    raise ApiError(404, "NOT_FOUND", "Endpoint tidak ada")


if WEB_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    API_PATHS = {"v1", "oauth", "healthz", "openapi.json", "docs", "redoc"}

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.rstrip("/") in API_PATHS or path.startswith(("v1/", "oauth/")):
            raise ApiError(404, "NOT_FOUND", "Endpoint tidak ada")
        return FileResponse(WEB_DIST / "index.html")
