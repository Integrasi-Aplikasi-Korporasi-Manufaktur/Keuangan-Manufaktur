"""Komposisi aplikasi FastAPI. Endpoint domain menyusul per fitur."""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import text

from features.dashboard.api import router as dashboard_router
from shared import auth, errors
from shared.db import engine
from shared.errors import ApiError

app = FastAPI(title="Keuangan Manufaktur", version="0.1.0")
errors.install(app)
app.include_router(dashboard_router)


class TokenRequest(BaseModel):
    client_id: str
    client_secret: str


@app.get("/healthz")
def healthz() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # health check harus menjawab walau database mati
        raise ApiError(503, "DATABASE_UNAVAILABLE", "PostgreSQL tidak dapat dijangkau") from exc
    return {"status": "ok", "database": "ok"}


@app.post("/oauth/token")
def token(body: TokenRequest) -> dict[str, object]:
    return auth.issue_token(body.client_id, body.client_secret)
