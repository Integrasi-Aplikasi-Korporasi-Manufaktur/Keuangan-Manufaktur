"""Klien checker kedua (fin-manager) untuk pembayaran besar dua checker.

Revision ID: 0020_fin_manager
Revises: 0019_payment_first_checker
Create Date: 2026-12-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0020_fin_manager"
down_revision = "0019_payment_first_checker"
branch_labels = None
depends_on = None

# Hash scrypt yang sama dengan fin-checker (0006_payments): secret demo yang sama.
MANAGER_HASH = (
    "d59d8074d2fd18d70a9292c2af7168ae:"
    "0847bbf8c484c1c81631787af4189f2e9c5c7d56c0993470ccb819a8a229a39d"
    "8025a43a1f97272614eb2c10b655e74db4e7d870efb835d78335295dce87bc53"
)


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO api_clients (client_id, secret_hash, scopes)"
            " VALUES ('fin-manager', :hash, 'dashboard:read,internal:write')"
            " ON CONFLICT (client_id) DO NOTHING"
        ).bindparams(hash=MANAGER_HASH)
    )


def downgrade() -> None:
    op.execute("DELETE FROM api_clients WHERE client_id = 'fin-manager'")
