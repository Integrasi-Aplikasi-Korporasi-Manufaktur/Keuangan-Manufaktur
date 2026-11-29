"""Cermin PO/GR di proses; sengaja tidak persisten (gelombang 2)."""

from __future__ import annotations

import threading

LOCK = threading.RLock()
PURCHASE_ORDERS: dict[str, dict] = {}
GOODS_RECEIPTS: dict[str, dict] = {}


def put_purchase_order(po_code: str, order: dict) -> bool:
    with LOCK:
        if po_code in PURCHASE_ORDERS:
            return False
        PURCHASE_ORDERS[po_code] = order
        return True


def get_purchase_order(po_code: str) -> dict | None:
    with LOCK:
        return PURCHASE_ORDERS.get(po_code)


def put_goods_receipt(gr_code: str, receipt: dict) -> bool:
    with LOCK:
        if gr_code in GOODS_RECEIPTS:
            return False
        GOODS_RECEIPTS[gr_code] = receipt
        return True


def get_goods_receipt(gr_code: str) -> dict | None:
    with LOCK:
        return GOODS_RECEIPTS.get(gr_code)


def reset() -> None:
    with LOCK:
        PURCHASE_ORDERS.clear()
        GOODS_RECEIPTS.clear()
