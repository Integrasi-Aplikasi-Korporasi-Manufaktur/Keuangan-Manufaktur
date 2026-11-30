"""Budget per cost center dan periode.

Revision ID: 0010_budget_periods
Revises: 0009_demo_seed
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010_budget_periods"
down_revision = "0009_demo_seed"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("budgets", sa.Column("period", sa.String(length=7), nullable=True))
    op.execute("UPDATE budgets SET period = '2026-11' WHERE period IS NULL")
    op.alter_column("budgets", "period", nullable=False)

    op.drop_constraint(
        "budget_reservations_cost_center_fkey",
        "budget_reservations",
        type_="foreignkey",
    )
    op.drop_constraint("budgets_pkey", "budgets", type_="primary")
    op.create_primary_key("budgets_pkey", "budgets", ["cost_center", "period"])
    op.create_check_constraint("ck_budgets_period", "budgets", "period LIKE '____-__'")
    op.create_foreign_key(
        "fk_budget_reservations_budget",
        "budget_reservations",
        "budgets",
        ["cost_center", "period"],
        ["cost_center", "period"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_budget_reservations_budget",
        "budget_reservations",
        type_="foreignkey",
    )
    op.drop_constraint("ck_budgets_period", "budgets", type_="check")
    op.drop_constraint("budgets_pkey", "budgets", type_="primary")
    op.create_primary_key("budgets_pkey", "budgets", ["cost_center"])
    op.create_foreign_key(
        "budget_reservations_cost_center_fkey",
        "budget_reservations",
        "budgets",
        ["cost_center"],
        ["cost_center"],
    )
    op.drop_column("budgets", "period")
