"""Aturan murni untuk slice vendor dan payroll. Tidak ada I/O di modul ini."""

from __future__ import annotations

from ..order_to_cash import BusinessRuleError, ppn_minor

Item = dict[str, object]


def _by_item(items: list[Item]) -> dict[str, tuple[int, int]]:
    result: dict[str, tuple[int, int]] = {}
    for item in items:
        code = str(item["item_code"])
        qty = int(item["qty"])
        price = int(item["unit_price_minor"])
        if code in result and result[code][1] != price:
            raise BusinessRuleError(
                "THREE_WAY_MATCH_FAILED", f"Harga {code} tidak konsisten"
            )
        previous_qty = result[code][0] if code in result else 0
        result[code] = (previous_qty + qty, price)
    return result


def po_total(items: list[Item]) -> int:
    return sum(int(item["qty"]) * int(item["unit_price_minor"]) for item in items)


def three_way_match(po_items: list[Item], gr_items: list[Item], bill_items: list[Item]) -> int:
    """Cocokkan kuantitas dan harga secara eksak; kembalikan subtotal tagihan."""
    ordered = _by_item(po_items)
    received = _by_item(gr_items)
    billed = _by_item(bill_items)
    for code, (billed_qty, billed_price) in billed.items():
        if code not in ordered or code not in received:
            raise BusinessRuleError("THREE_WAY_MATCH_FAILED", f"{code} tidak ada di PO/GR")
        ordered_qty, ordered_price = ordered[code]
        received_qty, received_price = received[code]
        if (
            billed_qty != received_qty
            or billed_qty > ordered_qty
            or billed_price != ordered_price
            or billed_price != received_price
        ):
            raise BusinessRuleError(
                "THREE_WAY_MATCH_FAILED", f"Selisih kuantitas atau harga pada {code}"
            )
    return po_total(bill_items)


def consignment_recognition(
    po_items: list[Item], gr_items: list[Item], item_code: str, qty: int, unit_price_minor: int
) -> dict[str, int]:
    """Utang dan HPP konsinyasi baru terbentuk saat bahan dikonsumsi."""
    ordered = _by_item(po_items)
    received = _by_item(gr_items)
    if item_code not in ordered or item_code not in received:
        raise BusinessRuleError("THREE_WAY_MATCH_FAILED", f"{item_code} tidak ada di PO/GR")
    ordered_qty, ordered_price = ordered[item_code]
    received_qty, received_price = received[item_code]
    if (
        qty > ordered_qty
        or qty > received_qty
        or unit_price_minor != ordered_price
        or unit_price_minor != received_price
    ):
        raise BusinessRuleError(
            "THREE_WAY_MATCH_FAILED", f"Selisih kuantitas atau harga pada {item_code}"
        )
    amount = qty * unit_price_minor
    tax = ppn_minor(amount)
    return {
        "amount_minor": amount,
        "ppn_minor": tax,
        "payable_minor": amount + tax,
        "hpp_minor": amount,
    }


def reserve_budget(
    remaining_minor: int, amount_minor: int, auto_approval_minor: int
) -> tuple[str, int]:
    if amount_minor > remaining_minor:
        raise BusinessRuleError(
            "BUDGET_INSUFFICIENT", f"Anggaran {remaining_minor} kurang dari {amount_minor}"
        )
    status = "APPROVED" if amount_minor <= auto_approval_minor else "PENDING_APPROVAL"
    return status, remaining_minor - amount_minor


def validate_payroll_total(lines: list[Item], total_minor: int) -> int:
    computed = sum(int(line["amount_minor"]) for line in lines)
    if computed != total_minor:
        raise BusinessRuleError(
            "PAYROLL_TOTAL_MISMATCH", f"Jumlah baris {computed} != total {total_minor}"
        )
    return computed
