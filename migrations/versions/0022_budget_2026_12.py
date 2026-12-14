"""Seed pagu anggaran periode 2026-12: salin pagu 2026-11 per cost center.

Transaksi Desember yang memeriksa sisa anggaran (reservasi bahan SCM,
reservasi HRM) gagal BUDGET_NOT_FOUND karena budgets hanya berisi
periode 2026-11. Upgrade menyalin total_minor 2026-11 apa adanya.

Revision ID: 0022_budget_2026_12
Revises: 0021_drop_api_keys
Create Date: 2026-12-14
"""

from __future__ import annotations

from alembic import op

revision = "0022_budget_2026_12"
down_revision = "0021_drop_api_keys"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO budgets (cost_center, period, total_minor) "
        "SELECT cost_center, '2026-12', total_minor FROM budgets "
        "WHERE period = '2026-11' "
        "ON CONFLICT (cost_center, period) DO NOTHING"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM budgets WHERE period = '2026-12' "
        "AND NOT EXISTS ("
        "SELECT 1 FROM budget_reservations r "
        "WHERE r.cost_center = budgets.cost_center AND r.period = budgets.period"
        ")"
    )
