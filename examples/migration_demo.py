"""Jalankan-check runner migrasi: terapkan, periksa skema, lalu mundurkan."""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from keuangan_manufaktur import migrate


def main() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        database = Path(temporary) / "migration.sqlite3"
        assert migrate.up(database) == ["0001_init", "0002_seed_demo"]
        applied, pending = migrate.status(database)
        assert applied == ["0001_init", "0002_seed_demo"] and pending == []
        assert migrate.up(database) == []

        with sqlite3.connect(database) as connection:
            assert connection.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0] == 10
            assert connection.execute("SELECT COUNT(*) FROM journal_lines").fetchone()[0] == 22
            assert connection.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0] == 3

        assert migrate.down("0002_seed_demo", database) == "0002_seed_demo"
        with sqlite3.connect(database) as connection:
            assert connection.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0] == 0
            assert connection.execute("SELECT COUNT(*) FROM journal_lines").fetchone()[0] == 0
            assert connection.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0] == 0

        assert migrate.down("0001_init", database) == "0001_init"
        with sqlite3.connect(database) as connection:
            table = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'journal_entries'"
            ).fetchone()
            assert table is None

    print("TEST DONE")


if __name__ == "__main__":
    main()
