"""Period close dan laporan turunan dari jurnal."""

from __future__ import annotations

import json
from datetime import date

from sqlalchemy import text

from shared.db import engine
from shared.errors import ApiError
from shared.journal import ASSETS, EXPENSES, LIABILITIES, REVENUE, close_date


def close_period(period: str, who: str, request_id: str) -> dict[str, object]:
    if date.today().isoformat() < close_date(period):
        raise ApiError(
            422,
            "PERIOD_CLOSE_TOO_EARLY",
            f"Periode {period} baru boleh ditutup pada {close_date(period)}",
        )
    with engine.begin() as connection:
        row = connection.execute(
            text("SELECT status FROM period_closes WHERE period = :period FOR UPDATE"),
            {"period": period},
        ).first()
        if row is not None and row.status == "CLOSED":
            closed = connection.execute(
                text(
                    "SELECT closed_at, closed_by FROM period_closes WHERE period = :period"
                ),
                {"period": period},
            ).one()
            return {
                "period": period,
                "status": "CLOSED",
                "closed_at": closed.closed_at.isoformat(),
                "closed_by": closed.closed_by,
            }
        closed = connection.execute(
            text(
                "INSERT INTO period_closes (period, status, closed_at, closed_by,"
                " closed_request_id) VALUES (:period, 'CLOSED', now(), :who, :request_id)"
                " ON CONFLICT (period) DO UPDATE SET status = 'CLOSED', closed_at = now(),"
                " closed_by = :who, closed_request_id = :request_id"
                " RETURNING closed_at"
            ),
            {"period": period, "who": who, "request_id": request_id},
        ).scalar_one()
        response = {
            "period": period,
            "status": "CLOSED",
            "closed_at": closed.isoformat(),
            "closed_by": who,
        }
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, '{}', :after_json, :request_id)"
            ),
            {
                "who": who,
                "what": f"period.close {period}",
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request_id,
            },
        )
        return response


def reopen_period(
    period: str, approval_ref: str, who: str, request_id: str
) -> dict[str, object]:
    with engine.begin() as connection:
        row = connection.execute(
            text(
                "SELECT status FROM period_closes WHERE period = :period FOR UPDATE"
            ),
            {"period": period},
        ).first()
        if row is None or row.status != "CLOSED":
            raise ApiError(409, "PERIOD_NOT_CLOSED", f"Periode {period} tidak sedang ditutup")
        closed_at = connection.execute(
            text(
                "UPDATE period_closes SET status = 'OPEN', reopened_at = now(),"
                " reopened_by = :who, approval_ref = :approval_ref"
                " WHERE period = :period RETURNING closed_at"
            ),
            {"period": period, "who": who, "approval_ref": approval_ref},
        ).scalar_one()
        response = {
            "period": period,
            "status": "OPEN",
            "approval_ref": approval_ref,
            "reopened_by": who,
        }
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, :before_json, :after_json, :request_id)"
            ),
            {
                "who": who,
                "what": f"period.reopen {period}",
                "before_json": f'{{"status": "CLOSED", "closed_at": "{closed_at.isoformat()}"}}',
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request_id,
            },
        )
        return response


def _balances(period: str | None = None, as_of: str | None = None) -> dict[str, int]:
    query = "SELECT account, SUM(debit_minor) - SUM(credit_minor) AS net FROM journal_lines"
    where = []
    params: dict[str, object] = {}
    if period is not None or as_of is not None:
        query += " JOIN journal_entries ON journal_entries.id = journal_lines.entry_id"
    if period is not None:
        where.append("journal_entries.period = :period")
        params["period"] = period
    if as_of is not None:
        where.append("journal_entries.posted_on <= :as_of")
        params["as_of"] = as_of
    if where:
        query += " WHERE " + " AND ".join(where)
    query += " GROUP BY account"
    with engine.connect() as connection:
        rows = connection.execute(text(query), params).all()
    return {row.account: int(row.net) for row in rows}


def profit_loss(period: str) -> dict[str, object]:
    balances = _balances(period=period)
    revenue = -balances.get("Pendapatan", 0)
    retur = balances.get("Retur Penjualan", 0)
    hpp = balances.get("HPP", 0)
    salary = balances.get("Beban Gaji", 0)
    repair = balances.get("Beban Perbaikan", 0)
    return {
        "period": period,
        "revenue_minor": revenue,
        "retur_minor": retur,
        "hpp_minor": hpp,
        "salary_expense_minor": salary,
        "repair_expense_minor": repair,
        "profit_minor": revenue - retur - hpp - salary - repair,
    }


def balance_sheet(as_of: str) -> dict[str, object]:
    balances = _balances(as_of=as_of)
    assets = {account: balances.get(account, 0) for account in ASSETS}
    liabilities = {account: -balances.get(account, 0) for account in LIABILITIES}
    profit = -sum(balances.get(account, 0) for account in REVENUE + EXPENSES)
    equity = -balances.get("Ekuitas", 0) + profit
    total_assets = sum(assets.values())
    total_liabilities_equity = sum(liabilities.values()) + equity
    return {
        "as_of": as_of,
        "assets": assets,
        "liabilities": liabilities,
        "equity_minor": equity,
        "total_assets_minor": total_assets,
        "total_liabilities_equity_minor": total_liabilities_equity,
        "balanced": total_assets == total_liabilities_equity,
    }
