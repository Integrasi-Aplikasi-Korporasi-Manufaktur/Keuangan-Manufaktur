"""Read model SQLite untuk dashboard mockup. Satu berkas lokal, stdlib saja."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from . import journal

DB_PATH = Path(os.environ.get("FINANCE_DB", "data/finance.sqlite3"))

SEED_ENTRIES = (
    journal.entry(
        "2026-01",
        "2026-01-01",
        "saldo awal simulasi",
        [
            journal.line("Kas", debit=200_000_000),
            journal.line("Persediaan", debit=100_000_000),
            journal.line("Ekuitas", credit=300_000_000),
        ],
    ),
    journal.entry(
        "2026-11",
        "2026-11-19",
        "invoice penjualan (seed)",
        [
            journal.line("Piutang", debit=111_000_000),
            journal.line("Pendapatan", credit=100_000_000),
            journal.line("PPN Keluar", credit=11_000_000),
        ],
    ),
    journal.entry(
        "2026-11",
        "2026-11-19",
        "DP dipotong (seed)",
        [
            journal.line("CustomerAdvance", debit=27_000_000),
            journal.line("Piutang", credit=27_000_000),
        ],
    ),
    journal.entry(
        "2026-11",
        "2026-11-19",
        "HPP (seed)",
        [
            journal.line("HPP", debit=62_000_000),
            journal.line("Persediaan", credit=62_000_000),
        ],
    ),
    journal.entry(
        "2026-11",
        "2026-11-19",
        "credit note (seed)",
        [
            journal.line("Retur Penjualan", debit=2_250_000),
            journal.line("Piutang", credit=2_250_000),
        ],
    ),
    journal.entry(
        "2026-11",
        "2026-11-20",
        "pembayaran invoice (seed)",
        [
            journal.line("Kas", debit=81_750_000),
            journal.line("Piutang", credit=81_750_000),
        ],
    ),
    journal.entry(
        "2026-11",
        "2026-11-25",
        "utang vendor (seed)",
        [
            journal.line("Persediaan", debit=19_980_000),
            journal.line("Utang Usaha", credit=19_980_000),
        ],
    ),
    journal.entry(
        "2026-11",
        "2026-11-26",
        "pembayaran vendor (seed)",
        [
            journal.line("Utang Usaha", debit=19_980_000),
            journal.line("Kas", credit=19_980_000),
        ],
    ),
    journal.entry(
        "2026-11",
        "2026-11-30",
        "accrual gaji (seed)",
        [
            journal.line("Beban Gaji", debit=80_218_841),
            journal.line("Utang Gaji", credit=80_218_841),
        ],
    ),
    journal.entry(
        "2026-12",
        "2026-12-01",
        "pembayaran payroll (seed)",
        [
            journal.line("Utang Gaji", debit=80_218_841),
            journal.line("Kas", credit=80_218_841),
        ],
    ),
)

SEED_EVENTS = (
    ("finance-staff", "invoice", {}, {"invoice_no": "INV-2026-0042"}, "seed-invoice-001"),
    (
        "finance-manager",
        "payment-approve",
        {"status": "PENDING"},
        {"status": "PAID"},
        "seed-payment-001",
    ),
    (
        "finance-manager",
        "period-close",
        {},
        {"period": "2026-11", "closed_at": "2026-12-05"},
        "seed-close-001",
    ),
)


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def init_db(path: Path = DB_PATH) -> None:
    """Buat skema dan isi seed sekali saja saat database masih kosong."""
    with _connect(path) as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS journal_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                period TEXT NOT NULL,
                posted_on TEXT NOT NULL,
                memo TEXT NOT NULL,
                lines_json TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                who TEXT NOT NULL,
                what TEXT NOT NULL,
                before_json TEXT NOT NULL,
                after_json TEXT NOT NULL,
                request_id TEXT NOT NULL
            )"""
        )
        if connection.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0]:
            return
        for entry in SEED_ENTRIES:
            connection.execute(
                "INSERT INTO journal_entries (period, posted_on, memo, lines_json) VALUES (?, ?, ?, ?)",
                (
                    entry["period"],
                    entry["date"],
                    entry["memo"],
                    json.dumps(entry["lines"], sort_keys=True),
                ),
            )
        for who, what, before, after, request_id in SEED_EVENTS:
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


def append_journal(entry: dict[str, object], path: Path = DB_PATH) -> None:
    with _connect(path) as connection:
        connection.execute(
            "INSERT INTO journal_entries (period, posted_on, memo, lines_json) VALUES (?, ?, ?, ?)",
            (
                entry["period"],
                entry["date"],
                entry["memo"],
                json.dumps(entry["lines"], sort_keys=True),
            ),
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
            "SELECT period, posted_on, memo, lines_json FROM journal_entries ORDER BY id"
        ).fetchall()
        events = connection.execute(
            """SELECT who, what, before_json, after_json, request_id
               FROM audit_events ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    entries = [
        {
            "period": row[0],
            "date": row[1],
            "memo": row[2],
            "lines": json.loads(row[3]),
        }
        for row in rows
    ]
    return {
        "source": "sqlite-seed",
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
