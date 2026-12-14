"""Seed pagu anggaran 2027: salin pagu 2026-12 ke 12 periode 2027.

Demo 2027 membutuhkan baris budgets untuk setiap periode bulanan: reservasi
dan GET remaining menolak periode tanpa baris anggaran (BUDGET_NOT_FOUND).
Upgrade menyalin total_minor 2026-12 apa adanya untuk setiap cost center.

Revision ID: 0023_budget_2027
Revises: 0022_budget_2026_12
Create Date: 2026-12-14
"""

from __future__ import annotations

from alembic import op

revision = "0023_budget_2027"
down_revision = "0022_budget_2026_12"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO budgets (cost_center, period, total_minor) "
        "SELECT b.cost_center, p.period, b.total_minor "
        "FROM budgets b CROSS JOIN (VALUES"
        " ('2027-01'), ('2027-02'), ('2027-03'), ('2027-04'),"
        " ('2027-05'), ('2027-06'), ('2027-07'), ('2027-08'),"
        " ('2027-09'), ('2027-10'), ('2027-11'), ('2027-12')"
        ") AS p(period) "
        "WHERE b.period = '2026-12' "
        "ON CONFLICT (cost_center, period) DO NOTHING"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM budgets WHERE period LIKE '2027-%' "
        "AND NOT EXISTS ("
        "SELECT 1 FROM budget_reservations r"
        " WHERE r.cost_center = budgets.cost_center AND r.period = budgets.period"
        ")"
    )
