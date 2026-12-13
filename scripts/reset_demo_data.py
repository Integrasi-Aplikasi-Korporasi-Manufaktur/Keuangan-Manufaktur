"""Hapus satu batch data demo/E2E dari database Keuangan tanpa menyisakan baris yatim.

Default dry-run. Eksekusi nyata wajib memakai --yes dan selalu membuat backup lebih dulu.

Contoh:
    python scripts/reset_demo_data.py --so-prefix SO-202612 --dry-run
    python scripts/reset_demo_data.py --so-prefix SO-202612 --confirm-db keuangan --yes

Skrip menghapus, untuk setiap sales order yang cocok prefix:
customer advance, invoice + item, payment + callback, credit note,
vendor debit note, production cost, jurnal, idempotency key, dan audit terkait.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
# Skrip ini juga dijalankan di host tanpa export manual; isi .env tanpa menimpa env yang ada.
_env_file = ROOT / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _key, _value = _line.split("=", 1)
        os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))

from shared.db import engine

CAPTION = {
    "callback_attempts": "callback",
    "payments": "payment",
    "credit_notes": "credit note",
    "vendor_debit_notes": "vendor debit note",
    "production_costs": "production cost",
    "customer_advances": "customer advance",
    "invoice_items": "invoice item",
    "invoices": "invoice",
    "journal_lines": "jurnal baris",
    "journal_entries": "jurnal entri",
    "idempotency_keys": "idempotency key",
    "audit_events": "audit",
}


def _ids(connection, sql: str, **params) -> list[str]:
    return [str(row[0]) for row in connection.execute(text(sql), params)]


def build_plan(connection, prefixes: list[str]) -> dict[str, list[str] | dict[str, list[str]]]:
    patterns = [f"{prefix}%" for prefix in prefixes]
    orders = _ids(
        connection,
        "SELECT DISTINCT sales_order_id FROM invoices WHERE sales_order_id LIKE ANY(:p)"
        " UNION SELECT DISTINCT sales_order_id FROM customer_advances"
        " WHERE sales_order_id LIKE ANY(:p)"
        " UNION SELECT DISTINCT order_code FROM production_costs"
        " WHERE order_code LIKE ANY(:p)",
        p=patterns,
    )
    if not orders:
        return {"orders": []}

    invoices = connection.execute(
        text(
            "SELECT id, invoice_no, journal_entry_id FROM invoices"
            " WHERE sales_order_id = ANY(:orders)"
        ),
        {"orders": orders},
    ).all()
    invoice_ids = [str(row.id) for row in invoices]
    invoice_nos = [row.invoice_no for row in invoices]
    advances = connection.execute(
        text(
            "SELECT id, journal_entry_id FROM customer_advances"
            " WHERE sales_order_id = ANY(:orders)"
        ),
        {"orders": orders},
    ).all()
    payments = (
        connection.execute(
            text(
                "SELECT id, journal_entry_id FROM payments"
                " WHERE invoice_id = ANY(:ids) OR reference_id = ANY(:invoice_nos)"
            ),
            {"ids": invoice_ids, "invoice_nos": invoice_nos},
        ).all()
        if invoice_ids or invoice_nos
        else []
    )
    credit_notes = (
        connection.execute(
            text(
                "SELECT id, complaint_id, journal_entry_id FROM credit_notes"
                " WHERE invoice_id = ANY(:ids)"
            ),
            {"ids": invoice_ids},
        ).all()
        if invoice_ids
        else []
    )
    complaint_ids = [row.complaint_id for row in credit_notes]
    debit_notes = (
        connection.execute(
            text("SELECT debit_note_no FROM vendor_debit_notes WHERE complaint_id = ANY(:c)"),
            {"c": complaint_ids},
        ).all()
        if complaint_ids
        else []
    )
    debit_note_nos = [row.debit_note_no for row in debit_notes]

    journal_ids: set[str] = set()
    for sql, params in (
        ("SELECT journal_entry_id FROM invoices WHERE id = ANY(:ids)", {"ids": invoice_ids}),
        (
            "SELECT journal_entry_id FROM customer_advances WHERE sales_order_id = ANY(:orders)",
            {"orders": orders},
        ),
        (
            "SELECT journal_entry_id FROM payments WHERE id = ANY(:ids)",
            {"ids": [str(row.id) for row in payments]},
        ),
        (
            "SELECT journal_entry_id FROM credit_notes WHERE id = ANY(:ids)",
            {"ids": [str(row.id) for row in credit_notes]},
        ),
    ):
        if "ids" in params and not params["ids"]:
            continue
        journal_ids.update(
            str(row[0])
            for row in connection.execute(text(sql), params)
            if row[0] is not None
        )

    keys = [f"customer-advance:{order}" for order in orders]
    keys += [f"invoice:{order}" for order in orders]
    keys += [f"production-cost:{order}" for order in orders]
    keys += [f"payment:INVOICE:{invoice_no}" for invoice_no in invoice_nos]
    keys += [f"payment:INVOICE:{invoice_no}:1" for invoice_no in invoice_nos]
    keys += [f"payment-approve:{row.id}" for row in payments]
    keys += [f"credit-note:{complaint}" for complaint in complaint_ids]
    keys += [f"vendor-debit-note:{complaint}" for complaint in complaint_ids]
    # Callback invoice.created, sales-order-status, dan vendor-debit-note dikirim dengan payment_id NULL.
    callback_keys = [f"invoice:{order}:created" for order in orders]
    callback_keys += [f"sales-order-status:{order}" for order in orders]
    callback_keys += [f"invoice:{order}:payment:{payment.id}" for order in orders for payment in payments]
    callback_keys += [f"vendor-debit-note:{complaint}" for complaint in complaint_ids]

    audit = [f"customer-advance.post {order}" for order in orders]
    audit += [f"production-cost.post {order}" for order in orders]
    audit += [f"invoice.post {invoice_no}" for invoice_no in invoice_nos]
    audit += [f"credit-note.post {complaint}" for complaint in complaint_ids]
    audit += [f"payment.create {row.id}" for row in payments]
    audit += [f"payment.approve {row.id}" for row in payments]
    audit += [f"vendor-debit-note.post {debit_no}" for debit_no in debit_note_nos]

    return {
        "orders": orders,
        "invoice_ids": invoice_ids,
        "payment_ids": [str(row.id) for row in payments],
        "credit_note_ids": [str(row.id) for row in credit_notes],
        "debit_note_nos": debit_note_nos,
        "complaint_ids": complaint_ids,
        "journal_ids": sorted(journal_ids),
        "keys": keys,
        "callback_keys": callback_keys,
        "audit": audit,
    }


def _condition(plan: dict, table: str) -> tuple[str, dict]:
    if table in ("customer_advances", "production_costs"):
        column = "sales_order_id" if table == "customer_advances" else "order_code"
        return f"{column} = ANY(:orders)", {"orders": plan["orders"]}
    if table in ("invoices", "payments", "credit_notes", "invoice_items"):
        column = "id" if table != "invoice_items" else "invoice_id"
        table_ids = {
            "invoices": plan["invoice_ids"],
            "invoice_items": plan["invoice_ids"],
            "payments": plan["payment_ids"],
            "credit_notes": plan["credit_note_ids"],
        }[table]
        return f"{column} = ANY(:ids)", {"ids": table_ids}
    if table == "vendor_debit_notes":
        return "complaint_id = ANY(:ids)", {"ids": plan["complaint_ids"]}
    if table == "callback_attempts":
        return (
            "(payment_id = ANY(:ids) OR idempotency_key = ANY(:callback_keys))",
            {"ids": plan["payment_ids"], "callback_keys": plan["callback_keys"]},
        )
    if table == "journal_lines":
        return "entry_id = ANY(:ids)", {"ids": plan["journal_ids"]}
    if table == "journal_entries":
        return "id = ANY(:ids)", {"ids": plan["journal_ids"]}
    if table == "idempotency_keys":
        return "key = ANY(:ids)", {"ids": plan["keys"]}
    if table == "audit_events":
        return "what = ANY(:ids)", {"ids": plan["audit"]}
    raise KeyError(table)


DELETE_ORDER = [
    "callback_attempts",
    "payments",
    "credit_notes",
    "vendor_debit_notes",
    "production_costs",
    "customer_advances",
    "invoice_items",
    "invoices",
    "journal_lines",
    "journal_entries",
    "idempotency_keys",
    "audit_events",
]


def summarize(connection, plan: dict) -> dict[str, int]:
    result: dict[str, int] = {}
    if not plan["orders"]:
        return result
    for table in DELETE_ORDER:
        where, params = _condition(plan, table)
        if not any(params.values()):
            result[table] = 0
            continue
        result[table] = int(
            connection.execute(text(f"SELECT count(*) FROM {table} WHERE {where}"), params).scalar()
        )
    return result


def execute(connection, plan: dict) -> dict[str, int]:
    result: dict[str, int] = {}
    for table in DELETE_ORDER:
        where, params = _condition(plan, table)
        if not any(params.values()):
            result[table] = 0
            continue
        result[table] = connection.execute(
            text(f"DELETE FROM {table} WHERE {where}"), params
        ).rowcount
    return result


def _snapshot(connection, plan: dict) -> dict[str, object]:
    snapshot: dict[str, object] = {"plan": plan, "tables": {}}
    for table in DELETE_ORDER:
        where, params = _condition(plan, table)
        if not any(params.values()):
            continue
        rows = connection.execute(text(f"SELECT * FROM {table} WHERE {where}"), params).mappings().all()
        snapshot["tables"][table] = [
            {key: value.isoformat() if isinstance(value, (date, datetime)) else value
             for key, value in row.items()}
            for row in rows
        ]
    return snapshot


def backup(connection, plan: dict, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    url = make_url(os.environ["DATABASE_URL"]) if "DATABASE_URL" in os.environ else make_url(str(engine.url))
    if shutil.which("pg_dump"):
        path = directory / f"reset-{stamp}.sql"
        env = {**os.environ, "PGPASSWORD": url.password or ""}
        command = [
            "pg_dump",
            "-h", url.host or "127.0.0.1",
            "-p", str(url.port or 5432),
            "-U", url.username or "",
            "-d", url.database or "",
            "-f", str(path),
        ]
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        if result.returncode == 0:
            return path
        print(f"pg_dump gagal ({result.stderr.strip()}); memakai backup JSON.", file=sys.stderr)
    path = directory / f"reset-{stamp}.json"
    path.write_text(json.dumps(_snapshot(connection, plan), indent=2, default=str), encoding="utf-8")
    return path


def _database_name() -> str:
    raw = os.environ.get("DATABASE_URL") or str(engine.url)
    return make_url(raw).database or ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Hapus data demo/E2E untuk sales order dengan prefix tertentu (default dry-run).",
        epilog=(
            "Contoh eksekusi:\n"
            "  python scripts/reset_demo_data.py --so-prefix SO-202612 --dry-run\n"
            "  python scripts/reset_demo_data.py --so-prefix SO-202612"
            " --confirm-db keuangan --yes\n"
            "Backup otomatis dibuat ke backups/ sebelum penghapusan."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--so-prefix", action="append", required=True,
                        help="Prefix sales order, boleh diulang. Contoh: SO-202612")
    parser.add_argument("--dry-run", action="store_true", help="Hitung saja (default)")
    parser.add_argument("--yes", action="store_true", help="Benar-benar menghapus")
    parser.add_argument("--confirm-db", help="Wajib dengan --yes: nama database tujuan")
    parser.add_argument("--backup-dir", default="backups", help="Folder backup (default: backups)")
    args = parser.parse_args(argv)

    if args.yes and args.dry_run:
        parser.error("--yes dan --dry-run tidak bisa dipakai bersamaan")
    if args.yes and args.confirm_db != _database_name():
        parser.error(
            f"--confirm-db wajib sama dengan database tujuan ({_database_name() or 'tidak diketahui'})"
        )
    if not args.yes and not args.dry_run:
        args.dry_run = True

    with engine.connect() as connection:
        plan = build_plan(connection, args.so_prefix)
        counts = summarize(connection, plan)
        total = sum(counts.values())
        print(f"Database: {_database_name()}")
        print(f"Prefix: {', '.join(args.so_prefix)}")
        print(f"Sales order cocok: {len(plan['orders'])}")
        for order in plan["orders"][:25]:
            print(f"  - {order}")
        if len(plan["orders"]) > 25:
            print(f"  ... dan {len(plan['orders']) - 25} lainnya")
        for table, count in counts.items():
            print(f"  {table}: {count} ({CAPTION[table]})")
        print(f"Total baris: {total}")
        if not plan["orders"]:
            print("Tidak ada yang perlu dihapus.")
            return 0
        if args.dry_run:
            print("Dry-run: tidak ada baris dihapus. Tambahkan --confirm-db <nama> --yes untuk eksekusi.")
            return 0

        path = backup(connection, plan, Path(args.backup_dir))
        print(f"Backup: {path}")
        with engine.begin() as transaction:
            deleted = execute(transaction, plan)
        print("Dihapus:")
        for table, count in deleted.items():
            print(f"  {table}: {count} ({CAPTION[table]})")
        print(f"Total dihapus: {sum(deleted.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
