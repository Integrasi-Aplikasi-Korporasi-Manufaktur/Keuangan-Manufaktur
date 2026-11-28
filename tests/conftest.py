import os

# Test dijalankan di dalam Compose; database test ada di service db.
os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://keuangan:keuangan@db:5432/keuangan_test"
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
                "TRUNCATE journal_lines, journal_entries, audit_events, api_tokens"
                " RESTART IDENTITY CASCADE"
            )
        )
