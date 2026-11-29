"""Komposisi aplikasi FastAPI. Endpoint domain menyusul per fitur."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text

from features.budget.api import router as budget_router
from features.dashboard.api import router as dashboard_router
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
app.include_router(invoice_router)
app.include_router(ledger_router)
app.include_router(budget_router)
app.include_router(vendor_router)
callbacks.start_worker()


class TokenRequest(BaseModel):
    client_id: str
    client_secret: str


@app.get("/healthz", responses={503: {"description": "PostgreSQL tidak dapat dijangkau"}})
def healthz() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # health check harus menjawab walau database mati
        raise ApiError(503, "DATABASE_UNAVAILABLE", "PostgreSQL tidak dapat dijangkau") from exc
    return {"status": "ok", "database": "ok"}


@app.post("/oauth/token", responses={401: {"description": "Client atau secret salah"}})
def token(body: TokenRequest) -> dict[str, object]:
    return auth.issue_token(body.client_id, body.client_secret)


if WEB_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    API_PATHS = {"v1", "oauth", "healthz", "openapi.json", "docs", "redoc"}

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.rstrip("/") in API_PATHS or path.startswith(("v1/", "oauth/")):
            raise ApiError(404, "NOT_FOUND", "Endpoint tidak ada")
        return FileResponse(WEB_DIST / "index.html")
