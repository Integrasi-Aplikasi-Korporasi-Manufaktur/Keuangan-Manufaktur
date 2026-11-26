"""Read model SQLite untuk dashboard mockup. Skema berasal dari `migrations/`."""

from __future__ import annotations

import json
import os
import sqlite3
from collections import defaultdict
from pathlib import Path

from shared import journal

DB_PATH = Path(os.environ.get("FINANCE_DB", "data/finance.sqlite3"))


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def append_journal(entry: dict[str, object], path: Path = DB_PATH) -> None:
    with _connect(path) as connection:
        cursor = connection.execute(
            "INSERT INTO journal_entries (period, posted_on, memo) VALUES (?, ?, ?)",
            (entry["period"], entry["date"], entry["memo"]),
        )
        entry_id = cursor.lastrowid
        connection.executemany(
            """INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor)
               VALUES (?, ?, ?, ?)""",
            [
                (
                    entry_id,
                    line["account"],
                    int(line.get("debit", 0)),
                    int(line.get("credit", 0)),
                )
                for line in entry["lines"]  # type: ignore[union-attr]
            ],
        )


def append_audit(
    who: str,
    what: str,
    before: object,
    after: object,
    request_id: str,
    path: Path = DB_PATH,
) -> None:
    with _connect(path) as connection:
        connection.execute(
            """INSERT INTO audit_events (who, what, before_json, after_json, request_id)
               VALUES (?, ?, ?, ?, ?)""",
            (
                who,
                what,
                json.dumps(before, sort_keys=True),
                json.dumps(after, sort_keys=True),
                request_id,
            ),
        )


def snapshot(
    *,
    period: str | None = None,
    as_of: str,
    limit: int = 50,
    path: Path = DB_PATH,
) -> dict[str, object]:
    """Ambil jurnal dan audit dari database, lalu hitung ringkasan dari jurnal."""
    with _connect(path) as connection:
        rows = connection.execute(
            "SELECT id, period, posted_on, memo FROM journal_entries ORDER BY id"
        ).fetchall()
        line_rows = connection.execute(
            "SELECT entry_id, account, debit_minor, credit_minor FROM journal_lines ORDER BY id"
        ).fetchall()
        events = connection.execute(
            """SELECT who, what, before_json, after_json, request_id
               FROM audit_events ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()

    lines: dict[int, list[dict[str, object]]] = defaultdict(list)
    for entry_id, account, debit, credit in line_rows:
        lines[entry_id].append({"account": account, "debit": debit, "credit": credit})
    entries = [
        {
            "period": row[1],
            "date": row[2],
            "memo": row[3],
            "lines": lines[row[0]],
        }
        for row in rows
    ]
    return {
        "source": "sqlite-migrations",
        "journal": [entry for entry in entries if period is None or entry["period"] == period],
        "audit": [
            {
                "who": event[0],
                "what": event[1],
                "before": json.loads(event[2]),
                "after": json.loads(event[3]),
                "request_id": event[4],
            }
            for event in events
        ],
        "profit_loss": journal.profit_loss(entries, period or as_of[:7]),
        "balance_sheet": journal.balance_sheet(entries, as_of),
    }
