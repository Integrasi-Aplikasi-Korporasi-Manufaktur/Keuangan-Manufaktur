"""Cermin PO/GR durabel agar vendor bill dan konsumsi bertahan setelah restart.

Sebelumnya cermin hanya di memori proses (scm_state.py). Setelah restart,
`POST /v1/vendor-bills` dan `POST /v1/material-consumptions` untuk PO lama
selalu gagal `404 PO_OR_GR_NOT_FOUND`, dan kiriman ulang hanya mengembalikan
respons idempoten tanpa mengisi ulang cermin.

Revision ID: 0017_scm_mirror
Revises: 0016_customer_advance_refunds
Create Date: 2026-12-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017_scm_mirror"
down_revision = "0016_customer_advance_refunds"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scm_purchase_orders",
        sa.Column("po_code", sa.Text(), primary_key=True),
        sa.Column("supplier_code", sa.Text(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "scm_goods_receipts",
        sa.Column("gr_code", sa.Text(), primary_key=True),
        sa.Column("po_code", sa.Text(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("ownership", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("ownership IN ('BUYER', 'SUPPLIER')", name="ck_scm_goods_receipts_ownership"),
    )


def downgrade() -> None:
    op.drop_table("scm_goods_receipts")
    op.drop_table("scm_purchase_orders")
