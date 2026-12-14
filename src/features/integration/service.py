"""Baca data hidup mitra lewat API mereka, dengan kredensial dari environment.

Satu section gagal tidak menggagalkan section lain: tiap section membawa
``ok`` sendiri sehingga UI bisa menampilkan error per tabel.
"""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import text

from shared.db import engine

TIMEOUT_SECONDS = 5.0
_TOKEN_CACHE: dict[str, tuple[str, float]] = {}
# target -> (env client_id, env client_secret, client_id default)
PARTNERS = {
    "CRM": ("CRM_CLIENT_ID", "CRM_CLIENT_SECRET", "keuangan"),
    "SCM": ("SCM_CLIENT_ID", "SCM_CLIENT_SECRET", "keuangan"),
    "HRM": ("HRM_CLIENT_ID", "HRM_CLIENT_SECRET", "kel2_keuangan"),
}
# ngrok free menampilkan halaman peringatan untuk User-Agent browser.
TRANSPORT_HEADERS = {"ngrok-skip-browser-warning": "true"}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _section(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"ok": True, "count": len(items), "items": items}


def _error(code: str, message: str, status: int | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if status is not None:
        error["status"] = status
    return {"ok": False, "error": error}


def _base(name: str) -> str:
    return os.getenv(name, "").rstrip("/")


def _request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    json: dict[str, Any] | None = None,
) -> httpx.Response:
    with httpx.Client(timeout=TIMEOUT_SECONDS, headers=TRANSPORT_HEADERS) as client:
        return client.request(method, url, headers=headers or {}, json=json)


def _message(body: Any, status: int) -> str:
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and error.get("message"):
            return str(error["message"])
        if body.get("message"):
            return str(body["message"])
        if body.get("detail"):
            return str(body["detail"])
    return f"Mitra membalas HTTP {status}"


def _read_list(
    url: str,
    headers: dict[str, str],
    *,
    items_key: str | None = None,
    title: str,
    auth: tuple[str, str] | None = None,
) -> dict[str, Any]:
    try:
        response = _request("GET", url, headers=headers)
        if response.status_code == 401 and auth is not None:
            _TOKEN_CACHE.pop(_cache_key(auth[0], auth[1]), None)
            token, _ = _partner_token(auth[0], auth[1], title)
            if token:
                response = _request("GET", url, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as exc:
        return _error("PARTNER_UNREACHABLE", f"{title} tidak dapat dijangkau: {type(exc).__name__}")
    try:
        body = response.json()
    except ValueError:
        body = None
    if response.status_code >= 400:
        return _error("PARTNER_ERROR", _message(body, response.status_code), response.status_code)
    if items_key is not None:
        items = body.get(items_key) if isinstance(body, dict) else None
    elif isinstance(body, list):
        items = body
    else:
        items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return _error("PARTNER_ERROR", f"{title} membalas bentuk data yang tidak dikenal")
    return _section([item for item in items if isinstance(item, dict)])


def _missing(name: str) -> dict[str, Any]:
    return _error("CONFIG_MISSING", f"{name} belum diisi di environment")


def _cache_key(target: str, base: str) -> str:
    return f"{target}:{base}"


def _partner_token(target: str, base: str, title: str) -> tuple[str | None, dict[str, Any] | None]:
    id_env, secret_env, default_id = PARTNERS[target]
    client_id = os.getenv(id_env, "") or default_id
    cached = _TOKEN_CACHE.get(_cache_key(target, base))
    if cached is not None and cached[1] > time.time() + 10:
        return cached[0], None
    try:
        response = _request(
            "POST",
            f"{base}/oauth/token",
            json={
                "client_id": client_id,
                "client_secret": os.getenv(secret_env, ""),
                "grant_type": "client_credentials",
            },
        )
    except httpx.HTTPError as exc:
        return None, _error("PARTNER_UNREACHABLE", f"{title} tidak dapat dijangkau: {type(exc).__name__}")
    try:
        body = response.json()
    except ValueError:
        body = None
    if response.status_code >= 400 or not isinstance(body, dict) or not body.get("access_token"):
        return None, _error("PARTNER_ERROR", _message(body, response.status_code), response.status_code)
    token = str(body["access_token"])
    _TOKEN_CACHE[_cache_key(target, base)] = (token, time.time() + int(body.get("expires_in", 3600)))
    return token, None


def _auth(target: str, base: str, title: str) -> tuple[dict[str, str] | None, dict[str, Any] | None]:
    token, error = _partner_token(target, base, title)
    if error is not None:
        return None, error
    return {"Authorization": f"Bearer {token}"}, None


def crm_snapshot() -> dict[str, Any]:
    base = _base("CRM_BASE_URL")
    if not base:
        missing = _missing("CRM_BASE_URL")
        return {"source": "CRM", "fetched_at": _now(),
                "sections": {"customers": missing, "sales_orders": missing, "complaints": missing}}
    headers, error = _auth("CRM", base, "CRM")
    if error is not None:
        return {"source": "CRM", "fetched_at": _now(),
                "sections": {"customers": error, "sales_orders": dict(error), "complaints": dict(error)}}
    assert headers is not None
    sections = {
        "customers": _read_list(f"{base}/v1/customers", headers, title="CRM", auth=("CRM", base)),
        "sales_orders": _read_list(f"{base}/v1/sales-orders", headers, title="CRM", auth=("CRM", base)),
        "complaints": _read_list(f"{base}/v1/complaints", headers, title="CRM", auth=("CRM", base)),
    }
    return {"source": "CRM", "fetched_at": _now(), "sections": sections}


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        number = float(str(value))
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else number


def crm_order_items(order_number: str) -> dict[str, Any]:
    """Barang dalam satu sales order CRM, untuk rincian DP di menu Persetujuan.

    Permintaan DP (POST /v1/customer-advances) hanya membawa nomor sales order,
    jadi daftar barang dibaca langsung dari GET /v1/sales-orders milik CRM.
    """
    base = _base("CRM_BASE_URL")
    if not base:
        return _missing("CRM_BASE_URL")
    headers, error = _auth("CRM", base, "CRM")
    if error is not None:
        return error
    assert headers is not None
    section = _read_list(f"{base}/v1/sales-orders", headers, title="CRM", auth=("CRM", base))
    if not section["ok"]:
        return section
    order = next(
        (
            row
            for row in section["items"]
            if order_number in {str(row.get("order_number")), str(row.get("id"))}
        ),
        None,
    )
    if order is None:
        return _error("ORDER_NOT_FOUND", f"Sales order {order_number} tidak ada di CRM")
    lines = order.get("items")
    if not isinstance(lines, list):
        return _error("PARTNER_ERROR", "CRM tidak menyertakan daftar barang pada sales order")
    items = [
        {
            "product_id": line.get("product_id"),
            "product_name": line.get("product_name"),
            "quantity": _number(line.get("quantity")),
            "unit_price_minor": _number(line.get("unit_price")),
            "discount_percent": _number(line.get("discount_percent")),
            "line_total_minor": _number(line.get("line_total")),
        }
        for line in lines
        if isinstance(line, dict)
    ]
    return {
        "ok": True,
        "order_number": order.get("order_number") or order_number,
        "count": len(items),
        "items": items,
    }


def hrm_snapshot() -> dict[str, Any]:
    base = _base("HRM_BASE_URL")
    if not base:
        missing = _missing("HRM_BASE_URL")
        return {"source": "HRM", "fetched_at": _now(),
                "sections": {"employees": missing, "manpower": missing}}
    headers, error = _auth("HRM", base, "HRM")
    if error is not None:
        return {"source": "HRM", "fetched_at": _now(),
                "sections": {"employees": error, "manpower": dict(error)}}
    assert headers is not None
    sections = {
        "employees": _read_list(
            f"{base}/api/v1/external/employees", headers, items_key="items", title="HRM", auth=("HRM", base)
        ),
        "manpower": _read_list(
            f"{base}/api/v1/external/manpower-requests", headers, items_key="items", title="HRM", auth=("HRM", base)
        ),
    }
    return {"source": "HRM", "fetched_at": _now(), "sections": sections}


def _mirror_rows(statement: str) -> list[dict[str, Any]]:
    with engine.connect() as connection:
        rows = connection.execute(text(statement)).mappings().all()
    return [dict(row) for row in rows]


def _mirror_sections() -> dict[str, dict[str, Any]]:
    queries = {
        "purchase_orders": (
            "SELECT po_code, supplier_code, total_minor, created_at"
            " FROM scm_purchase_orders ORDER BY created_at DESC, po_code"
        ),
        "goods_receipts": (
            "SELECT gr_code, po_code, ownership, created_at"
            " FROM scm_goods_receipts ORDER BY created_at DESC, gr_code"
        ),
        "vendor_bills": (
            "SELECT bill_no, po_code, bill_date, payable_minor, paid_minor, status"
            " FROM vendor_bills ORDER BY bill_date DESC, id"
        ),
    }
    sections: dict[str, dict[str, Any]] = {}
    for name, statement in queries.items():
        try:
            rows = _mirror_rows(statement)
        except Exception as exc:  # database cermin bisa belum dimigrasi
            sections[name] = _error("MIRROR_ERROR", f"Cermin {name} gagal dibaca: {type(exc).__name__}")
            continue
        for row in rows:
            for key, value in tuple(row.items()):
                if hasattr(value, "isoformat"):
                    row[key] = value.isoformat()
        sections[name] = _section(rows)
    return sections


def scm_snapshot() -> dict[str, Any]:
    base = _base("SCM_BASE_URL")
    if not base:
        missing = _missing("SCM_BASE_URL")
        products = missing
    else:
        headers, error = _auth("SCM", base, "SCM")
        if error is not None:
            products = error
        else:
            assert headers is not None
            products = _read_list(
                f"{base}/v1/scm/products",
                headers,
                items_key="data",
                title="SCM",
                auth=("SCM", base),
            )
    sections = {"products": products, **_mirror_sections()}
    return {"source": "SCM", "fetched_at": _now(), "sections": sections}
