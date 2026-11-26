"""Aturan murni untuk mockup order-to-cash. Tidak ada I/O di modul ini."""

from __future__ import annotations

from datetime import datetime, timedelta


class BusinessRuleError(Exception):
    """Aturan bisnis yang ditolak dengan status 422."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def ppn_minor(amount_minor: int) -> int:
    """PPN 11% dalam satuan minor, tanpa float."""
    return amount_minor * 11 // 100


def check_credit(
    existing_exposure_minor: int,
    order_amount_minor: int,
    credit_limit_minor: int,
) -> dict[str, object]:
    exposure = existing_exposure_minor + order_amount_minor
    remaining = credit_limit_minor - exposure
    if remaining < 0:
        raise BusinessRuleError(
            "CREDIT_LIMIT_EXCEEDED",
            f"Exposure {exposure} melebihi limit {credit_limit_minor}",
        )
    return {
        "decision": "APPROVED",
        "exposure_minor": exposure,
        "remaining_limit_minor": remaining,
    }


def build_invoice(
    order_amount_minor: int,
    shipped_at: str,
    term_days: int,
    advance_minor: int,
) -> dict[str, object]:
    if term_days < 0:
        raise BusinessRuleError("TERM_INVALID", "term_days tidak boleh negatif")
    tax = ppn_minor(order_amount_minor)
    total = order_amount_minor + tax
    applied = min(advance_minor, total)
    shipped = datetime.fromisoformat(shipped_at.replace("Z", "+00:00"))
    return {
        "subtotal_minor": order_amount_minor,
        "ppn_minor": tax,
        "total_minor": total,
        "advance_applied_minor": applied,
        "receivable_minor": total - applied,
        "due_date": (shipped.date() + timedelta(days=term_days)).isoformat(),
    }


def apply_credit_note(receivable_minor: int, amount_minor: int) -> dict[str, int]:
    tax = ppn_minor(amount_minor)
    total = amount_minor + tax
    remaining = receivable_minor - total
    if remaining < 0:
        raise BusinessRuleError(
            "CREDIT_NOTE_EXCEEDS_RECEIVABLE",
            "Credit note melebihi sisa piutang",
        )
    return {
        "amount_minor": amount_minor,
        "ppn_minor": tax,
        "total_minor": total,
        "receivable_minor": remaining,
    }


def allocate_payment(receivable_minor: int, paid_minor: int) -> tuple[str, int]:
    """Kembalikan status boundary dan sisa tagihan."""
    if paid_minor > receivable_minor:
        raise BusinessRuleError(
            "PAYMENT_EXCEEDS_RECEIVABLE",
            "Pembayaran melebihi sisa tagihan",
        )
    remaining = receivable_minor - paid_minor
    return ("PAID" if remaining == 0 else "PARTIAL"), remaining
