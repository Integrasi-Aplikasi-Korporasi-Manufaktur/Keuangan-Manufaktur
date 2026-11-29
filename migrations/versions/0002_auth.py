"""Tabel auth per divisi: klien demo dan token opaque.

Revision ID: 0002_auth
Revises: 0001_baseline
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_auth"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

CLIENTS = [
    (
        "crm-kel7",
        "c86c98a568127900d49348e3aa88b97b:1eb85bfdf749baef5411e1251d3f0d73b25576e836a0e48a817058474444d1af68e7333ff232dcfa2dab15a7c8ec95e4b3f4cf3c07874198b2fd5d47b265c512",
        "dashboard:read,ar:write",
    ),
    (
        "scm-kel8",
        "890b38996ceef88486fa34e1f389ee9d:8c80f4707973fa5632ad0cfd89579ebf0dae744e0a15f58924107991e970a1498b1809ec3d72baf4e0e27bf9277309d11718a2dd6ca81e1249bd33651b874c6d",
        "dashboard:read,ap:write",
    ),
    (
        "hrm-kel12",
        "5d3d7a11b26d62e3588d40feaf3027f4:ffe68be61a0b7525c6e0b4c1e3d33cb5705778cfca561a7331846cd25dc532f1ba4ff553c06c3f2e10c25ce3f90ae80f43ba7fef0364cb89f1dcba23a7eb1630",
        "dashboard:read,payroll:write",
    ),
    (
        "fin-demo",
        "9f76bb93badffe76e6d1e6bde2970fc5:b464ee219cae33488fb44904e53bd1d19c161691d790b68054ab218e371975cf2f43ed9a97af66fb5e2d5c9301c328d3f15cd8b7a4497b3e3b849c0d17e76441",
        "dashboard:read,ar:write,ap:write,payroll:write,internal:write",
    ),
]


def upgrade() -> None:
    op.create_table(
        "api_clients",
        sa.Column("client_id", sa.Text(), primary_key=True),
        sa.Column("secret_hash", sa.Text(), nullable=False),
        sa.Column("scopes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "api_tokens",
        sa.Column("token_hash", sa.Text(), primary_key=True),
        sa.Column(
            "client_id",
            sa.Text(),
            sa.ForeignKey("api_clients.client_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_api_tokens_expires_at", "api_tokens", ["expires_at"])

    clients = sa.table(
        "api_clients",
        sa.column("client_id", sa.Text()),
        sa.column("secret_hash", sa.Text()),
        sa.column("scopes", sa.Text()),
    )
    op.bulk_insert(
        clients,
        [
            {"client_id": client_id, "secret_hash": secret_hash, "scopes": scopes}
            for client_id, secret_hash, scopes in CLIENTS
        ],
    )


def downgrade() -> None:
    op.drop_index("idx_api_tokens_expires_at", table_name="api_tokens")
    op.drop_table("api_tokens")
    op.drop_table("api_clients")
