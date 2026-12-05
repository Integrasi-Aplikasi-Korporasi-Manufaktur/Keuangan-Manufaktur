"""Samakan cost center produksi menjadi CC-200 di semua divisi.

SCM mengirim PRD-01 untuk anggaran bahan, HRM memakai CC-200 untuk
departemen produksi. Satu kode kanonik CC-200 dipakai di kedua sisi.
Urutan upgrade mengikuti FK budget_reservations -> budgets (cost_center, period):
insert baris CC-200 dulu, pindahkan reservasi, baru hapus baris PRD-01.
"""

from __future__ import annotations

from alembic import op

revision = "0015_cost_center_cc200"
down_revision = "0014_callback_method"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO budgets (cost_center, period, total_minor) "
        "SELECT 'CC-200', period, total_minor FROM budgets "
        "WHERE cost_center = 'PRD-01' "
        "ON CONFLICT (cost_center, period) DO NOTHING"
    )
    op.execute(
        "UPDATE budget_reservations SET cost_center = 'CC-200' WHERE cost_center = 'PRD-01'"
    )
    op.execute("DELETE FROM budgets WHERE cost_center = 'PRD-01'")


def downgrade() -> None:
    op.execute(
        "INSERT INTO budgets (cost_center, period, total_minor) "
        "SELECT 'PRD-01', period, total_minor FROM budgets "
        "WHERE cost_center = 'CC-200' "
        "ON CONFLICT (cost_center, period) DO NOTHING"
    )
    op.execute(
        "UPDATE budget_reservations SET cost_center = 'PRD-01' WHERE cost_center = 'CC-200'"
    )
    op.execute("DELETE FROM budgets WHERE cost_center = 'CC-200'")
