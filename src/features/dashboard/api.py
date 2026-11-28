from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query

from features.dashboard.postgres import snapshot
from shared.auth import Client, require_scope

router = APIRouter()


@router.get("/v1/dashboard")
def dashboard(
    period: str | None = None,
    as_of: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    client: Client = Depends(require_scope("dashboard:read")),
) -> dict[str, object]:
    return snapshot(period=period, as_of=as_of or date.today().isoformat(), limit=limit)
