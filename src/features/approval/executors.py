"""Pemetaan jenis persetujuan ke fungsi posting aslinya.

Argumen yang disimpan saat permintaan masuk dipakai ulang apa adanya saat disetujui,
termasuk Idempotency-Key dan identitas pemohon, sehingga hasilnya sama persis dengan
posting langsung.
"""

from __future__ import annotations

from features.approval.service import Executor
from features.budget import repository as budget
from features.order_to_cash import repository as order_to_cash
from features.vendor_payroll import repository as vendor_payroll


def _common(args: dict) -> dict:
    return {
        "payload": args["payload"],
        "key": args["key"],
        "payload_hash": args["payload_hash"],
        "request_id": args["request_id"],
    }


EXECUTORS: dict[str, Executor] = {
    "INVOICE": lambda a: order_to_cash.post_invoice(**_common(a), client_id=a["actor"]),
    "CREDIT_NOTE": lambda a: order_to_cash.post_credit_note(**_common(a), client_id=a["actor"]),
    "CUSTOMER_ADVANCE": lambda a: order_to_cash.post_customer_advance(**_common(a), client_id=a["actor"]),
    "CUSTOMER_ADVANCE_REFUND": lambda a: order_to_cash.post_customer_advance_refund(
        **_common(a), client_id=a["actor"]
    ),
    "VENDOR_BILL": lambda a: vendor_payroll.post_vendor_bill(**_common(a), actor=a["actor"]),
    "VENDOR_DEBIT_NOTE": lambda a: vendor_payroll.post_vendor_debit_note(**_common(a), actor=a["actor"]),
    "PURCHASE_ORDER": lambda a: vendor_payroll.post_purchase_order(**_common(a), actor=a["actor"]),
    "PAYROLL_ACCRUAL": lambda a: vendor_payroll.post_payroll_accrual(**_common(a), actor=a["actor"]),
    "BUDGET_RESERVATION": lambda a: budget.post_reservation(**_common(a), actor=a["actor"]),
    "MATERIAL_BUDGET_RESERVATION": lambda a: budget.post_reservation(**_common(a), actor=a["actor"], reuse=True),
    "MATERIAL_CONSUMPTION": lambda a: vendor_payroll.post_material_consumption(**_common(a), actor=a["actor"]),
    "PRODUCTION_COST": lambda a: vendor_payroll.post_production_cost(**_common(a), actor=a["actor"]),
}
