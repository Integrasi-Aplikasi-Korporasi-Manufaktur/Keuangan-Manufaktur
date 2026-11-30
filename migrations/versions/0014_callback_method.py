"""Kolom method pada callback_attempts untuk PATCH status sales order.

Revision ID: 0014_callback_method
Revises: 0013_api_keys
Create Date: 2026-12-01
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014_callback_method"
down_revision = "0013_api_keys"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "callback_attempts",
        sa.Column("method", sa.Text(), nullable=False, server_default="POST"),
    )


def downgrade() -> None:
    op.drop_column("callback_attempts", "method")
