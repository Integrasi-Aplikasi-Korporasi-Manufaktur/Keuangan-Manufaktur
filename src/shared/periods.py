"""Guard periode tertutup untuk seluruh mutasi uang."""

from __future__ import annotations

from sqlalchemy import text

from shared.errors import ApiError


def ensure_open(connection, period: str) -> None:
    row = connection.execute(
        text("SELECT status FROM period_closes WHERE period = :period"),
        {"period": period},
    ).first()
    if row is not None and row.status == "CLOSED":
        raise ApiError(422, "PERIOD_CLOSED", f"Periode {period} sudah ditutup")
