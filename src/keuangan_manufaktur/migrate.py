"""Runner migrasi SQL berbasis stdlib untuk SQLite.

File migrasi bersifat immutable setelah dipakai. Perubahan skema dan data
disimpan di file terpisah, satu pasang `.up.sql` dan `.down.sql` per versi.
"""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

DB_PATH = Path(os.environ.get("FINANCE_DB", "data/finance.sqlite3"))
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
BOOTSTRAP = """CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def _statements(sql: str):
    buffer = ""
    for line in sql.splitlines():
        buffer += line + "\n"
        if sqlite3.complete_statement(buffer):
            yield buffer.strip()
            buffer = ""
    if buffer.strip():
        yield buffer.strip()


def _files(suffix: str) -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob(f"*.{suffix}.sql"))


def _version(path: Path, suffix: str) -> str:
    return path.name[: -len(f".{suffix}.sql")]


def status(path: Path = DB_PATH) -> tuple[list[str], list[str]]:
    with _connect(path) as connection:
        connection.execute(BOOTSTRAP)
        applied = [row[0] for row in connection.execute("SELECT version FROM schema_migrations ORDER BY version")]
    pending = [
        _version(file, "up")
        for file in _files("up")
        if _version(file, "up") not in applied
    ]
    return applied, pending


def up(path: Path = DB_PATH) -> list[str]:
    applied, _ = status(path)
    done: list[str] = []
    with _connect(path) as connection:
        for file in _files("up"):
            version = _version(file, "up")
            if version in applied:
                continue
            for statement in _statements(file.read_text(encoding="utf-8")):
                connection.execute(statement)
            connection.execute("INSERT INTO schema_migrations (version) VALUES (?)", (version,))
            done.append(version)
    return done


def down(version: str, path: Path = DB_PATH) -> str:
    file = MIGRATIONS_DIR / f"{version}.down.sql"
    if not file.exists():
        raise ValueError(f"File down tidak ada untuk {version}")
    with _connect(path) as connection:
        connection.execute(BOOTSTRAP)
        row = connection.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?", (version,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Versi {version} belum diterapkan")
        for statement in _statements(file.read_text(encoding="utf-8")):
            connection.execute(statement)
        connection.execute("DELETE FROM schema_migrations WHERE version = ?", (version,))
    return version


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    command = args[0] if args else "up"
    if command == "up":
        done = up()
        print(f"diterapkan: {', '.join(done) or 'tidak ada'}")
    elif command == "down":
        if len(args) != 2:
            raise SystemExit("pakai: python -m keuangan_manufaktur.migrate down NNNN_nama")
        print(f"dimundurkan: {down(args[1])}")
    elif command == "status":
        applied, pending = status()
        print(f"diterapkan: {', '.join(applied) or 'tidak ada'}")
        print(f"tertunda: {', '.join(pending) or 'tidak ada'}")
    else:
        raise SystemExit("perintah dikenal: up, down, status")


if __name__ == "__main__":
    main()
