"""Proxy integrasi: section error terpisah, kredensial dari environment."""

from __future__ import annotations

import httpx

from features.integration import service


def test_crm_sections_isolated(monkeypatch):
    monkeypatch.setenv("CRM_BASE_URL", "https://crm.example")
    monkeypatch.setenv("CRM_CLIENT_ID", "keuangan")
    monkeypatch.setenv("CRM_CLIENT_SECRET", "rahasia")
    monkeypatch.delenv("CRM_API_KEY", raising=False)

    def fake_request(method, url, *, headers=None, json=None):
        if url.endswith("/oauth/token"):
            assert json["grant_type"] == "client_credentials"
            assert json["client_id"] == "keuangan"
            return httpx.Response(200, json={"access_token": "tok-crm", "expires_in": 3600})
        assert headers == {"Authorization": "Bearer tok-crm"}
        if url.endswith("/v1/customers"):
            return httpx.Response(200, json=[{"code": "CUST-001"}])
        if url.endswith("/v1/sales-orders"):
            return httpx.Response(500, json={"error": {"message": "rusak"}})
        raise httpx.ConnectError("mati")

    monkeypatch.setattr(service, "_request", fake_request)
    body = service.crm_snapshot()
    sections = body["sections"]

    assert sections["customers"] == {"ok": True, "count": 1, "items": [{"code": "CUST-001"}]}
    assert sections["sales_orders"]["ok"] is False
    assert sections["sales_orders"]["error"] == {
        "code": "PARTNER_ERROR",
        "message": "rusak",
        "status": 500,
    }
    assert sections["complaints"]["error"]["code"] == "PARTNER_UNREACHABLE"


def test_hrm_token_failure_marks_both_sections(monkeypatch):
    monkeypatch.setenv("HRM_BASE_URL", "https://hrm.example")

    def fake_request(method, url, *, headers=None, json=None):
        return httpx.Response(401, json={"detail": "client_secret salah"})

    monkeypatch.setattr(service, "_request", fake_request)
    sections = service.hrm_snapshot()["sections"]

    for name in ("employees", "manpower"):
        assert sections[name]["ok"] is False
        assert sections[name]["error"]["status"] == 401
        assert sections[name]["error"]["message"] == "client_secret salah"


def test_hrm_lists_read_items_wrapper(monkeypatch):
    monkeypatch.setenv("HRM_BASE_URL", "https://hrm.example")
    monkeypatch.setenv("HRM_CLIENT_ID", "klien")
    monkeypatch.setenv("HRM_CLIENT_SECRET", "rahasia")

    def fake_request(method, url, *, headers=None, json=None):
        if url.endswith("/oauth/token"):
            return httpx.Response(200, json={"access_token": "tok"})
        assert headers == {"Authorization": "Bearer tok"}
        return httpx.Response(200, json={"total": 2, "items": [{"a": 1}, {"a": 2}]})

    monkeypatch.setattr(service, "_request", fake_request)
    sections = service.hrm_snapshot()["sections"]

    assert sections["employees"]["count"] == 2
    assert sections["manpower"]["count"] == 2


def test_scm_products_and_mirror(monkeypatch):
    monkeypatch.setenv("SCM_BASE_URL", "https://scm.example")
    monkeypatch.setenv("SCM_CLIENT_ID", "keuangan")
    monkeypatch.setenv("SCM_CLIENT_SECRET", "rahasia-scm")
    monkeypatch.delenv("SCM_API_KEY", raising=False)

    def fake_request(method, url, *, headers=None, json=None):
        if url.endswith("/oauth/token"):
            assert json["grant_type"] == "client_credentials"
            assert json["client_id"] == "keuangan"
            return httpx.Response(200, json={"access_token": "tok-scm", "expires_in": 3600})
        assert headers == {"Authorization": "Bearer tok-scm"}
        return httpx.Response(200, json={"data": [{"product_id": "AIR-001"}]})

    monkeypatch.setattr(service, "_request", fake_request)
    monkeypatch.setattr(
        service,
        "_mirror_rows",
        lambda statement: [{"po_code": "PO-1", "created_at": "2026-12-01 00:00:00"}],
    )
    sections = service.scm_snapshot()["sections"]

    assert sections["products"]["items"] == [{"product_id": "AIR-001"}]
    assert sections["purchase_orders"]["items"][0]["po_code"] == "PO-1"
    assert sections["vendor_bills"]["count"] == 1


def test_missing_base_reports_config(monkeypatch):
    monkeypatch.delenv("CRM_BASE_URL", raising=False)
    sections = service.crm_snapshot()["sections"]
    assert sections["customers"]["error"]["code"] == "CONFIG_MISSING"


def _crm_orders(monkeypatch, orders):
    monkeypatch.setenv("CRM_BASE_URL", "https://crm.example")
    monkeypatch.setenv("CRM_CLIENT_ID", "keuangan")
    monkeypatch.setenv("CRM_CLIENT_SECRET", "rahasia")
    service._TOKEN_CACHE.clear()

    def fake_request(method, url, *, headers=None, json=None):
        if url.endswith("/oauth/token"):
            return httpx.Response(200, json={"access_token": "tok-crm", "expires_in": 3600})
        assert url.endswith("/v1/sales-orders")
        return httpx.Response(200, json=orders)

    monkeypatch.setattr(service, "_request", fake_request)


def test_crm_order_items_maps_lines(monkeypatch):
    _crm_orders(
        monkeypatch,
        [
            {"id": 1, "order_number": "SO-OTHER", "items": []},
            {
                "id": 2,
                "order_number": "SO-202612-0002",
                "items": [
                    {"product_id": "PIPA-01", "product_name": "Pipa baja", "unit_price": "150000",
                     "quantity": 10, "discount_percent": 0, "line_total": 1500000},
                    {"product_id": "PAPAN-01", "product_name": "Papan kayu", "unit_price": 80000,
                     "quantity": 5, "discount_percent": 5, "line_total": 380000},
                ],
            },
        ],
    )

    body = service.crm_order_items("SO-202612-0002")

    assert body["ok"] is True
    assert body["count"] == 2
    assert body["items"][0] == {
        "product_id": "PIPA-01",
        "product_name": "Pipa baja",
        "quantity": 10,
        "unit_price_minor": 150000,
        "discount_percent": 0,
        "line_total_minor": 1500000,
    }
    assert body["items"][1]["product_name"] == "Papan kayu"


def test_crm_order_items_unknown_order(monkeypatch):
    _crm_orders(monkeypatch, [{"id": 1, "order_number": "SO-OTHER", "items": []}])

    body = service.crm_order_items("SO-TIDAK-ADA")

    assert body["ok"] is False
    assert body["error"]["code"] == "ORDER_NOT_FOUND"


def test_crm_order_items_missing_base(monkeypatch):
    monkeypatch.delenv("CRM_BASE_URL", raising=False)

    assert service.crm_order_items("SO-1")["error"]["code"] == "CONFIG_MISSING"
