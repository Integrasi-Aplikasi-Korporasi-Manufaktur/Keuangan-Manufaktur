"""Reservasi anggaran dan sisa per cost center."""

from __future__ import annotations

import json

from sqlalchemy import text

from features.vendor_payroll.service import BusinessRuleError, reserve_budget
from shared import idempotency
from shared.db import engine
from shared.errors import ApiError


def cost_center_exists(connection, cost_center: str) -> bool:
    return (
        connection.execute(
            text("SELECT 1 FROM budgets WHERE cost_center = :cost_center LIMIT 1"),
            {"cost_center": cost_center},
        ).first()
        is not None
    )


def remaining(connection, cost_center: str, period: str | None = None) -> int | None:
    params: dict[str, object] = {"cost_center": cost_center}
    budget_filter = ""
    reservation_filter = ""
    if period is not None:
        budget_filter = " AND period = :period"
        reservation_filter = " AND period = :period"
        params["period"] = period
    row = connection.execute(
        text(
            "SELECT (SELECT COALESCE(SUM(total_minor), 0) FROM budgets"
            f" WHERE cost_center = :cost_center{budget_filter})"
            " - (SELECT COALESCE(SUM(amount_minor), 0) FROM budget_reservations"
            " WHERE cost_center = :cost_center AND released_at IS NULL"
            f"{reservation_filter}) AS remaining"
        ),
        params,
    ).one()
    if not cost_center_exists(connection, cost_center):
        return None
    if period is not None and row.remaining == 0:
        budget_exists = connection.execute(
            text(
                "SELECT 1 FROM budgets WHERE cost_center = :cost_center"
                " AND period = :period"
            ),
            {"cost_center": cost_center, "period": period},
        ).first()
        if budget_exists is None:
            return None
    return int(row.remaining)


def reserve(
    connection,
    *,
    kind: str,
    external_ref: str,
    cost_center: str,
    period: str,
    amount_minor: int,
    auto_approval_minor: int,
    reuse: bool = False,
) -> dict[str, object]:
    existing = connection.execute(
        text(
            "SELECT id, amount_minor, status, released_at FROM budget_reservations"
            " WHERE kind = :kind AND external_ref = :external_ref"
        ),
        {"kind": kind, "external_ref": external_ref},
    ).first()
    if existing is not None:
        if not reuse or existing.released_at is not None:
            raise ApiError(409, "RESERVATION_EXISTS", f"Reservasi {external_ref} sudah ada")
        if int(existing.amount_minor) != amount_minor:
            raise ApiError(
                409,
                "RESERVATION_AMOUNT_MISMATCH",
                f"Reservasi {external_ref} bernilai {existing.amount_minor},"
                f" permintaan {amount_minor}",
            )
        current = remaining(connection, cost_center, period)
        return {
            "reservation_id": existing.id,
            "status": existing.status,
            "amount_minor": int(existing.amount_minor),
            "remaining_minor": int(current) if current is not None else 0,
        }
    current = remaining(connection, cost_center, period)
    if current is None:
        if cost_center_exists(connection, cost_center):
            raise ApiError(
                404,
                "BUDGET_NOT_FOUND",
                f"Budget {cost_center} periode {period} tidak ada",
            )
        raise ApiError(404, "COST_CENTER_NOT_FOUND", f"Cost center {cost_center} tidak ada")
    try:
        status, new_remaining = reserve_budget(current, amount_minor, auto_approval_minor)
    except BusinessRuleError as exc:
        raise ApiError(422, exc.code, exc.message) from None
    reservation_id = connection.execute(
        text(
            "INSERT INTO budget_reservations (kind, external_ref, cost_center, period,"
            " amount_minor, status) VALUES (:kind, :external_ref, :cost_center, :period,"
            " :amount_minor, :status) RETURNING id"
        ),
        {
            "kind": kind,
            "external_ref": external_ref,
            "cost_center": cost_center,
            "period": period,
            "amount_minor": amount_minor,
            "status": status,
        },
    ).scalar_one()
    return {
        "reservation_id": reservation_id,
        "status": status,
        "amount_minor": amount_minor,
        "remaining_minor": new_remaining,
    }


def release(
    connection,
    *,
    kind: str,
    external_ref: str | None = None,
    cost_center: str | None = None,
    period: str | None = None,
) -> int:
    query = (
        "UPDATE budget_reservations SET released_at = now()"
        " WHERE released_at IS NULL AND kind = :kind"
    )
    params: dict[str, object] = {"kind": kind}
    if external_ref is not None:
        query += " AND external_ref = :external_ref"
        params["external_ref"] = external_ref
    if cost_center is not None:
        query += " AND cost_center = :cost_center"
        params["cost_center"] = cost_center
    if period is not None:
        query += " AND period = :period"
        params["period"] = period
    return connection.execute(text(query), params).rowcount or 0


def report(period: str | None = None) -> dict[str, int]:
    params: dict[str, object] = {}
    budget_filter = ""
    reservation_filter = ""
    if period is not None:
        budget_filter = " WHERE b.period = :period"
        reservation_filter = " AND r.period = :period"
        params["period"] = period
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT b.cost_center, SUM(b.total_minor) - COALESCE(("
                " SELECT SUM(r.amount_minor) FROM budget_reservations r"
                " WHERE r.cost_center = b.cost_center AND r.released_at IS NULL"
                f"{reservation_filter}"
                "), 0) AS remaining"
                f" FROM budgets b{budget_filter}"
                " GROUP BY b.cost_center ORDER BY b.cost_center"
            ),
            params,
        ).all()
    return {row.cost_center: int(row.remaining) for row in rows}


def detail(period: str | None = None) -> dict[str, object]:
    """Budget per (cost_center, period) and the reservations that bind it."""
    params: dict[str, object] = {}
    budget_filter = ""
    reservation_filter = ""
    if period is not None:
        budget_filter = " WHERE b.period = :period"
        reservation_filter = " WHERE period = :period"
        params["period"] = period
    with engine.connect() as connection:
        budget_rows = connection.execute(
            text(
                "SELECT b.cost_center, b.period, b.total_minor,"
                " COALESCE(SUM(r.amount_minor) FILTER (WHERE r.released_at IS NULL), 0) AS committed,"
                " COALESCE(SUM(r.amount_minor) FILTER (WHERE r.released_at IS NOT NULL), 0) AS released"
                f" FROM budgets b LEFT JOIN budget_reservations r"
                " ON r.cost_center = b.cost_center AND r.period = b.period"
                f"{budget_filter}"
                " GROUP BY b.cost_center, b.period ORDER BY b.period DESC, b.cost_center"
            ),
            params,
        ).all()
        reservation_rows = connection.execute(
            text(
                "SELECT external_ref, kind, cost_center, period, amount_minor, status,"
                " released_at, created_at FROM budget_reservations"
                f"{reservation_filter}"
                " ORDER BY (released_at IS NULL) DESC, created_at DESC"
            ),
            params,
        ).all()
    return {
        "periods": [
            {
                "cost_center": row.cost_center,
                "period": row.period,
                "total_minor": int(row.total_minor),
                "committed_minor": int(row.committed),
                "released_minor": int(row.released),
                "remaining_minor": int(row.total_minor) - int(row.committed),
            }
            for row in budget_rows
        ],
        "reservations": [
            {
                "external_ref": row.external_ref,
                "kind": row.kind,
                "cost_center": row.cost_center,
                "period": row.period,
                "amount_minor": int(row.amount_minor),
                "status": row.status,
                "released_at": row.released_at.isoformat() if row.released_at else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in reservation_rows
        ],
    }


def post_reservation(
    *,
    payload: dict,
    key: str,
    payload_hash: str,
    actor: str,
    request_id: str,
    reuse: bool = False,
) -> tuple[int, dict]:
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return stored
        result = reserve(
            connection,
            kind=payload["kind"],
            external_ref=payload["external_ref"],
            cost_center=payload["cost_center"],
            period=payload["period"],
            amount_minor=payload["amount_minor"],
            auto_approval_minor=payload["auto_approval_minor"],
            reuse=reuse,
        )
        response = {
            "reservation_id": result["reservation_id"],
            "kind": payload["kind"],
            "status": result["status"],
            "amount_minor": result["amount_minor"],
            "remaining_minor": result["remaining_minor"],
        }
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, '{}', :after_json, :request_id)"
            ),
            {
                "who": actor,
                "what": f"budget-reservation.post {payload['external_ref']}",
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request_id,
            },
        )
        idempotency.write(connection, key, payload_hash, 201, response)
    return 201, response
