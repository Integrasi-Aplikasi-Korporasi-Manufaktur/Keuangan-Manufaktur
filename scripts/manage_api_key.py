"""Buat, daftar, dan cabut API key masuk tanpa menyimpan plaintext."""

from __future__ import annotations

import argparse
import hashlib
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import text

from shared.db import engine


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create(name: str, scopes: str) -> None:
    key = secrets.token_urlsafe(32)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO api_keys (name, key_hash, scopes)"
                " VALUES (:name, :hash, :scopes)"
            ),
            {"name": name, "hash": _hash(key), "scopes": scopes},
        )
    print(key)


def list_keys() -> None:
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT name, scopes, active FROM api_keys ORDER BY name")
        ).all()
    for row in rows:
        print(f"{row.name}\t{row.scopes}\t{'active' if row.active else 'revoked'}")


def revoke(name: str) -> None:
    with engine.begin() as connection:
        result = connection.execute(
            text("UPDATE api_keys SET active = false WHERE name = :name"),
            {"name": name},
        )
    if result.rowcount == 0:
        raise SystemExit(f"API key {name} tidak ada")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    create_parser = commands.add_parser("create")
    create_parser.add_argument("--name", required=True)
    create_parser.add_argument(
        "--scopes",
        default="dashboard:read,ar:write,ap:write,payroll:write,internal:write",
    )

    commands.add_parser("list")

    revoke_parser = commands.add_parser("revoke")
    revoke_parser.add_argument("--name", required=True)

    args = parser.parse_args()
    if args.command == "create":
        create(args.name, args.scopes)
    elif args.command == "list":
        list_keys()
    else:
        revoke(args.name)


if __name__ == "__main__":
    main()
