"""Dry-run reset demo: hitungan benar dan tidak ada baris yang berubah."""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text

from shared.db import engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import reset_demo_data as reset  # noqa: E402

SO = "SO-RESET-2026-01-0001"


def _seed() -> None:
    with engine.begin() as connection:
        advance_journal = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES ('2026-01', '2026-01-05', 'CustomerAdvance reset') RETURNING id"
            )
        ).scalar_one()
        invoice_journal = connection.execute(
            text(
                "INSERT INTO journal_entries (period, posted_on, memo)"
                " VALUES ('2026-01', '2026-01-05', 'Invoice reset') RETURNING id"
            )
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO customer_advances (sales_order_id, customer_id, received_on,"
                " amount_minor, remaining_minor, status, journal_entry_id)"
                " VALUES (:so, 'CUST-X', '2026-01-05', 100, 0, 'APPLIED', :journal)"
            ),
            {"so": SO, "journal": advance_journal},
        )
        invoice_id = connection.execute(
            text(
                "INSERT INTO invoices (invoice_no, sales_order_id, customer_id, invoice_date,"
                " due_date, term_days, subtotal_minor, tax_minor, total_minor, paid_minor,"
                " status, journal_entry_id)"
                " VALUES ('INV-RESET-1', :so, 'CUST-X', '2026-01-05', '2026-02-04', 30,"
                " 1000, 110, 1110, 0, 'ISSUED', :journal) RETURNING id"
            ),
            {"so": SO, "journal": invoice_journal},
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO invoice_items (invoice_id, line_no, description, quantity,"
                " unit_price_minor, amount_minor) VALUES (:id, 1, 'barang', 1, 1000, 1000)"
            ),
            {"id": invoice_id},
        )
        connection.execute(
            text(
                "INSERT INTO payments (reference_type, reference_id, invoice_id, paid_on,"
                " amount_minor, status, maker)"
                " VALUES ('INVOICE', 'INV-RESET-1', :id, '2026-01-06', 1110, 'PENDING', 'fin-demo')"
            ),
            {"id": invoice_id},
        )
        connection.execute(
            text(
                "INSERT INTO idempotency_keys (key, payload_hash, status_code, response_json)"
                " VALUES (:key, 'hash', 201, '{}')"
            ),
            {"key": f"customer-advance:{SO}"},
        )
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES ('crm-kel7', :what, '{}', '{}', 'req-reset')"
            ),
            {"what": f"customer-advance.post {SO}"},
        )
        connection.execute(
            text(
                "INSERT INTO callback_attempts (url, payload_json, idempotency_key, request_id)"
                " VALUES ('http://crm/callback', '{}', :key, 'req-reset')"
            ),
            {"key": f"invoice:{SO}:created"},
        )


def test_dry_run_counts_without_deleting() -> None:
    _seed()
    with engine.connect() as connection:
        plan = reset.build_plan(connection, ["SO-RESET-2026-01"])
        counts = reset.summarize(connection, plan)

    assert plan["orders"] == [SO]
    assert counts["customer_advances"] == 1
    assert counts["invoices"] == 1
    assert counts["invoice_items"] == 1
    assert counts["payments"] == 1
    assert counts["journal_entries"] == 2
    assert counts["idempotency_keys"] == 1
    assert counts["callback_attempts"] == 1

    with engine.connect() as connection:
        remaining = connection.execute(
            text("SELECT count(*) FROM customer_advances WHERE sales_order_id = :so"), {"so": SO}
        ).scalar()
    assert remaining == 1


def test_unknown_prefix_deletes_nothing() -> None:
    with engine.connect() as connection:
        plan = reset.build_plan(connection, ["SO-TIDAK-ADA"])
        assert reset.summarize(connection, plan) == {}


def test_execute_deletes_callback_without_payment_id() -> None:
    _seed()
    with engine.begin() as connection:
        plan = reset.build_plan(connection, ["SO-RESET-2026-01"])
        deleted = reset.execute(connection, plan)
        remaining = connection.execute(
            text("SELECT count(*) FROM callback_attempts WHERE idempotency_key = :key"),
            {"key": f"invoice:{SO}:created"},
        ).scalar()
    assert deleted["callback_attempts"] == 1
    assert remaining == 0
