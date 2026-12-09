"""Gerbang persetujuan manual: jenis permintaan, mitra tujuan, dan saklar per jenis."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Kind:
    label: str
    target: str  # mitra yang menerima callback keputusan


KINDS: dict[str, Kind] = {
    "INVOICE": Kind("Invoice penjualan", "CRM"),
    "CREDIT_NOTE": Kind("Credit note komplain", "CRM"),
    "CUSTOMER_ADVANCE": Kind("DP pelanggan", "CRM"),
    "CUSTOMER_ADVANCE_REFUND": Kind("Refund DP pelanggan", "CRM"),
    "VENDOR_BILL": Kind("Tagihan vendor", "SCM"),
    "VENDOR_DEBIT_NOTE": Kind("Debit note vendor", "SCM"),
    "PAYROLL_ACCRUAL": Kind("Payroll accrual", "HRM"),
    "BUDGET_RESERVATION": Kind("Reservasi anggaran gaji", "HRM"),
    "PURCHASE_ORDER": Kind("Purchase order", "SCM"),
    "MATERIAL_BUDGET_RESERVATION": Kind("Reservasi anggaran material", "SCM"),
    "MATERIAL_CONSUMPTION": Kind("Konsumsi material konsinyasi", "SCM"),
    "PRODUCTION_COST": Kind("Biaya produksi", "SCM"),
}

Executor = Callable[[dict], tuple[int, dict]]


def enabled_kinds() -> set[str]:
    """Jenis yang wajib persetujuan, dari MANUAL_APPROVAL_KINDS (pisah koma, atau ALL)."""
    raw = os.environ.get("MANUAL_APPROVAL_KINDS", "")
    values = {value.strip().upper() for value in raw.split(",") if value.strip()}
    if "ALL" in values:
        return set(KINDS)
    return values & set(KINDS)


def gate(
    kind: str,
    *,
    args: dict,
    reference: str,
    amount_minor: int | None,
    execute: Executor,
) -> tuple[int, dict]:
    """Posting langsung bila jenis tidak wajib persetujuan; selain itu masuk antrean (202)."""
    if kind not in enabled_kinds():
        return execute(args)
    from features.approval import repository

    return repository.submit(kind, args=args, reference=reference, amount_minor=amount_minor)
