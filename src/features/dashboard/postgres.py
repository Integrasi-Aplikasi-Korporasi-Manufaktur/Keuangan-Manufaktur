"""Read model dashboard dari PostgreSQL. Laporan dihitung ulang dari jurnal."""

from __future__ import annotations

import json
from collections import defaultdict

from sqlalchemy import text

from shared import journal
from shared.db import engine


def snapshot(*, period: str | None, as_of: str, limit: int = 50) -> dict[str, object]:
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT id, period, posted_on, memo FROM journal_entries ORDER BY id")
        ).all()
        line_rows = connection.execute(
            text("SELECT entry_id, account, debit_minor, credit_minor FROM journal_lines ORDER BY id")
        ).all()
        events = connection.execute(
            text(
                "SELECT who, what, before_json, after_json, request_id FROM audit_events"
                " ORDER BY id DESC LIMIT :limit"
            ),
            {"limit": limit},
        ).all()

    lines: dict[int, list[dict[str, object]]] = defaultdict(list)
    for entry_id, account, debit, credit in line_rows:
        lines[entry_id].append({"account": account, "debit": debit, "credit": credit})
    entries = [
        {
            "period": row.period,
            "date": row.posted_on.isoformat(),
            "memo": row.memo,
            "lines": lines[row.id],
        }
        for row in rows
    ]
    return {
        "journal": [item for item in entries if period is None or item["period"] == period],
        "audit": [
            {
                "who": event.who,
                "what": event.what,
                "before": json.loads(event.before_json),
                "after": json.loads(event.after_json),
                "request_id": event.request_id,
            }
            for event in events
        ],
        "profit_loss": journal.profit_loss(entries, period or as_of[:7]),
        "balance_sheet": journal.balance_sheet(entries, as_of),
    }
