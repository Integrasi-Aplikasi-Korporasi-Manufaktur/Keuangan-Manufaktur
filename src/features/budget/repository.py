"""Reservasi anggaran dan sisa per cost center."""

from __future__ import annotations

from sqlalchemy import text

from features.vendor_payroll.service import BusinessRuleError, reserve_budget
from shared.db import engine
from shared.errors import ApiError


def remaining(connection, cost_center: str, period: str | None = None) -> int | None:
    join = " ON r.cost_center = b.cost_center"
    params: dict[str, object] = {"cost_center": cost_center}
    if period is not None:
        join += " AND r.period = :period"
        params["period"] = period
    row = connection.execute(
        text(
            "SELECT b.total_minor - COALESCE(SUM(r.amount_minor)"
            " FILTER (WHERE r.released_at IS NULL), 0) AS remaining"
            f" FROM budgets b LEFT JOIN budget_reservations r{join}"
            " WHERE b.cost_center = :cost_center GROUP BY b.total_minor"
        ),
        params,
    ).first()
    return None if row is None else int(row.remaining)


def reserve(
    connection,
    *,
    kind: str,
    external_ref: str,
    cost_center: str,
    period: str,
    amount_minor: int,
    auto_approval_minor: int,
) -> dict[str, object]:
    existing = connection.execute(
        text(
            "SELECT id FROM budget_reservations WHERE kind = :kind"
            " AND external_ref = :external_ref"
        ),
        {"kind": kind, "external_ref": external_ref},
    ).first()
    if existing is not None:
        raise ApiError(409, "RESERVATION_EXISTS", f"Reservasi {external_ref} sudah ada")
    current = remaining(connection, cost_center, period)
    if current is None:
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


def report() -> dict[str, int]:
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT b.cost_center, b.total_minor - COALESCE(SUM(r.amount_minor)"
                " FILTER (WHERE r.released_at IS NULL), 0) AS remaining"
                " FROM budgets b LEFT JOIN budget_reservations r"
                " ON r.cost_center = b.cost_center GROUP BY b.cost_center, b.total_minor"
                " ORDER BY b.cost_center"
            )
        ).all()
    return {row.cost_center: int(row.remaining) for row in rows}
