"""Endpoint period close, reopen, dan laporan jurnal."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from features.ledger.repository import (
    balance_sheet,
    close_period,
    journal_entries,
    journal_entry,
    profit_loss,
    reopen_period,
)
from shared.auth import Client, require_scope
from shared.errors import ApiError

router = APIRouter()


def _period(value: str) -> str:
    try:
        datetime.strptime(value, "%Y-%m")
    except ValueError:
        raise ApiError(400, "PERIOD_INVALID", f"Periode {value} harus format YYYY-MM") from None
    if len(value) != 7 or value[4] != "-":
        raise ApiError(400, "PERIOD_INVALID", f"Periode {value} harus format YYYY-MM")
    return value


class ReopenRequest(BaseModel):
    approval_ref: str = Field(min_length=1)


@router.post("/v1/periods/{period}/close", responses={400: {"description": "Format periode salah"}, 422: {"description": "Periode belum boleh ditutup"}})
def close(
    period: str,
    request: Request,
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return close_period(_period(period), client.client_id, request.state.request_id)


@router.post("/v1/periods/{period}/reopen", responses={400: {"description": "Format periode salah"}, 409: {"description": "Periode tidak sedang ditutup"}})
def reopen(
    period: str,
    body: ReopenRequest,
    request: Request,
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return reopen_period(
        _period(period), body.approval_ref, client.client_id, request.state.request_id
    )


@router.get("/v1/reports/profit-loss", responses={400: {"description": "Format periode salah"}})
def report_profit_loss(
    period: str | None = Query(default=None),
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return profit_loss(_period(period or date.today().strftime("%Y-%m")))


@router.get("/v1/reports/balance-sheet", responses={400: {"description": "Format tanggal salah"}})
def report_balance_sheet(
    as_of: date | None = Query(default=None),
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return balance_sheet((as_of or date.today()).isoformat())


@router.get("/v1/journal-entries", responses={400: {"description": "Format periode salah"}})
def list_journal(
    period: str | None = Query(default=None),
    account: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    if period is not None:
        _period(period)
    return journal_entries(period=period, account=account, limit=limit, offset=offset)


@router.get("/v1/journal-entries/{entry_id}", responses={404: {"description": "Jurnal tidak ada"}})
def get_journal(
    entry_id: int,
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return journal_entry(entry_id)
