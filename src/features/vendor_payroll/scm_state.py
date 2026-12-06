"""Cermin PO/GR yang durabel di PostgreSQL.

Dulu hanya dict di memori proses: setelah restart, vendor bill dan konsumsi untuk
PO lama gagal permanen karena cerminnya hilang dan kiriman ulang hanya memutar
respons idempoten. Sekarang disimpan di tabel `scm_purchase_orders`/`scm_goods_receipts`.
"""

from __future__ import annotations

import json

from sqlalchemy import text

from shared.db import engine


def _decode(value, driver):
    if isinstance(value, str):
        return json.loads(value)
    return value if value is not None else driver


def put_purchase_order(po_code: str, order: dict, connection=None) -> bool:
    params = {
        "po_code": po_code,
        "supplier_code": order["supplier_code"],
        "items": json.dumps(order["items"]),
        "total_minor": order["total_minor"],
    }
    if connection is not None:  # ikut transaksi pemanggil agar reservasi dan cermin tidak terpisah
        return _insert_purchase_order(connection, params) > 0
    with engine.begin() as own:
        return _insert_purchase_order(own, params) > 0


def _insert_purchase_order(connection, params: dict) -> int:
    # DO NOTHING: kiriman ulang setelah restart memulihkan cermin tanpa menggagalkan transaksi.
    return connection.execute(
        text(
            "INSERT INTO scm_purchase_orders (po_code, supplier_code, items, total_minor)"
            " VALUES (:po_code, :supplier_code, CAST(:items AS jsonb), :total_minor)"
            " ON CONFLICT (po_code) DO NOTHING"
        ),
        params,
    ).rowcount


def get_purchase_order(po_code: str) -> dict | None:
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT supplier_code, items, total_minor FROM scm_purchase_orders WHERE po_code = :id"),
            {"id": po_code},
        ).first()
    if row is None:
        return None
    return {"supplier_code": row.supplier_code, "items": _decode(row.items, []),
            "total_minor": int(row.total_minor)}


def put_goods_receipt(gr_code: str, receipt: dict, connection=None) -> bool:
    params = {
        "gr_code": gr_code,
        "po_code": receipt["po_code"],
        "items": json.dumps(receipt["items"]),
        "ownership": receipt["ownership"],
    }
    if connection is not None:
        return _insert_goods_receipt(connection, params) > 0
    with engine.begin() as own:
        return _insert_goods_receipt(own, params) > 0


def _insert_goods_receipt(connection, params: dict) -> int:
    return connection.execute(
        text(
            "INSERT INTO scm_goods_receipts (gr_code, po_code, items, ownership)"
            " VALUES (:gr_code, :po_code, CAST(:items AS jsonb), :ownership)"
            " ON CONFLICT (gr_code) DO NOTHING"
        ),
        params,
    ).rowcount


def get_goods_receipt(gr_code: str) -> dict | None:
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT po_code, items, ownership FROM scm_goods_receipts WHERE gr_code = :id"),
            {"id": gr_code},
        ).first()
    if row is None:
        return None
    return {"po_code": row.po_code, "items": _decode(row.items, []), "ownership": row.ownership}


def reset() -> None:
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE scm_goods_receipts, scm_purchase_orders"))
