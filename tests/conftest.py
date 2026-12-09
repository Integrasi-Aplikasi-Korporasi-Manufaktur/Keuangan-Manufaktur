import os

# Test dijalankan di dalam Compose; jangan pernah memakai database utama.
os.environ.setdefault("CALLBACK_WORKER", "0")
# Suite lama menguji posting langsung; gerbang persetujuan diaktifkan per test.
os.environ["MANUAL_APPROVAL_KINDS"] = ""

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://keuangan:keuangan@db:5432/keuangan_test",
)

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from shared.db import engine


@pytest.fixture(scope="session", autouse=True)
def schema() -> None:
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def clean_tables() -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE approval_requests, payroll_accrual_lines, payroll_accruals, vendor_debit_notes, production_costs,"
                " material_consumptions, vendor_bills, budget_reservations, callback_attempts,"
                " payments, period_closes, credit_notes, customer_advances, idempotency_keys,"
                " invoice_items, invoices, journal_lines, journal_entries, audit_events,"
                " api_keys, api_tokens, scm_goods_receipts, scm_purchase_orders"
                " RESTART IDENTITY CASCADE"
            )
        )
