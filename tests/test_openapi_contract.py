"""Kunci permukaan API: path, method, dan status code harus sama dengan kontrak."""

from app.main import app

# (method, path): (status sukses, seluruh status yang dideklarasikan)
EXPECTED: dict[tuple[str, str], tuple[str, set[str]]] = {
    ("GET", "/healthz"): ("200", {"200", "503"}),
    ("POST", "/oauth/token"): ("200", {"200", "400", "401"}),
    ("GET", "/v1/dashboard"): ("200", {"200", "400"}),
    ("GET", "/v1/integration/crm"): ("200", {"200"}),
    ("GET", "/v1/integration/crm/sales-orders/{order_number}/items"): ("200", {"200", "400"}),
    ("GET", "/v1/integration/hrm"): ("200", {"200"}),
    ("GET", "/v1/integration/scm"): ("200", {"200"}),
    ("POST", "/v1/invoices"): ("201", {"201", "202", "400", "409", "422"}),
    ("POST", "/v1/credit-checks"): ("200", {"200", "400"}),
    ("POST", "/v1/discounts/calculate"): ("200", {"200", "400"}),
    ("POST", "/v1/customer-advances"): ("201", {"201", "202", "400", "409", "422"}),
    ("POST", "/v1/customer-advance-refunds"): ("201", {"201", "202", "400", "404", "409", "422"}),
    ("POST", "/v1/credit-notes"): ("201", {"201", "202", "400", "404", "409", "422"}),
    ("GET", "/v1/reports/aging"): ("200", {"200", "400"}),
    ("GET", "/v1/payment-obligations"): ("200", {"200", "400"}),
    ("GET", "/v1/payments"): ("200", {"200", "400"}),
    ("POST", "/v1/payments"): ("201", {"201", "400", "404", "409", "422"}),
    ("POST", "/v1/payments/{payment_id}/approve"): (
        "200",
        {"200", "400", "404", "409", "422"},
    ),
    ("POST", "/v1/periods/{period}/close"): ("200", {"200", "400", "422"}),
    ("POST", "/v1/periods/{period}/reopen"): ("200", {"200", "400", "409"}),
    ("GET", "/v1/reports/profit-loss"): ("200", {"200", "400"}),
    ("GET", "/v1/reports/balance-sheet"): ("200", {"200", "400"}),
    ("GET", "/v1/journal-entries"): ("200", {"200", "400"}),
    ("GET", "/v1/journal-entries/{entry_id}"): ("200", {"200", "400", "404"}),
    ("POST", "/v1/budget-reservations"): (
        "201",
        {"201", "202", "400", "404", "409", "422"},
    ),
    ("POST", "/v1/material-budget-reservations"): (
        "201",
        {"201", "202", "400", "404", "409", "422"},
    ),
    ("GET", "/v1/budgets/{cost_center}/remaining"): ("200", {"200", "400", "404"}),
    ("GET", "/v1/reports/budget"): ("200", {"200", "400"}),
    ("POST", "/v1/purchase-orders"): ("201", {"201", "202", "400", "404", "409", "422"}),
    ("POST", "/v1/goods-receipts"): ("201", {"201", "400", "404", "409", "422"}),
    ("POST", "/v1/vendor-bills"): ("201", {"201", "202", "400", "404", "409", "422"}),
    ("POST", "/v1/material-consumptions"): ("201", {"201", "202", "400", "404", "409", "422"}),
    ("POST", "/v1/production-costs"): ("201", {"201", "202", "400", "409", "422"}),
    ("POST", "/v1/vendor-debit-notes"): ("201", {"201", "202", "400", "409", "422"}),
    ("POST", "/v1/payroll-accruals"): ("201", {"201", "202", "400", "409", "422"}),
    ("GET", "/v1/payroll-accruals/{run_id}"): ("200", {"200", "400", "404"}),
    ("GET", "/v1/approvals"): ("200", {"200", "400"}),
    ("GET", "/v1/approvals/stream"): ("200", {"200", "400", "401"}),
    ("GET", "/v1/approvals/{approval_id}"): ("200", {"200", "400", "404"}),
    ("POST", "/v1/approvals/{approval_id}/approve"): ("200", {"200", "400", "404", "409", "422"}),
    ("POST", "/v1/approvals/{approval_id}/reject"): ("200", {"200", "400", "404", "409", "422"}),
}


def test_openapi_surface_matches_contract() -> None:
    paths = app.openapi()["paths"]
    actual = {
        (method.upper(), path)
        for path, operations in paths.items()
        for method in operations
    }
    assert actual == set(EXPECTED), {
        "hilang": sorted(set(EXPECTED) - actual),
        "tidak_terdaftar": sorted(actual - set(EXPECTED)),
    }

    mismatches = {}
    for (method, path), (success, expected_codes) in EXPECTED.items():
        declared = set(paths[path][method.lower()]["responses"])
        if success not in declared or declared != expected_codes:
            mismatches[f"{method} {path}"] = {
                "harapan": sorted(expected_codes),
                "openapi": sorted(declared),
            }
    assert mismatches == {}


IDEMPOTENT = {
    ("POST", "/v1/invoices"),
    ("POST", "/v1/customer-advances"),
    ("POST", "/v1/credit-notes"),
    ("POST", "/v1/payments"),
    ("POST", "/v1/payments/{payment_id}/approve"),
    ("POST", "/v1/budget-reservations"),
    ("POST", "/v1/material-budget-reservations"),
    ("POST", "/v1/purchase-orders"),
    ("POST", "/v1/goods-receipts"),
    ("POST", "/v1/vendor-bills"),
    ("POST", "/v1/material-consumptions"),
    ("POST", "/v1/production-costs"),
    ("POST", "/v1/vendor-debit-notes"),
    ("POST", "/v1/payroll-accruals"),
}


def test_openapi_marks_idempotency_key_required_only_where_enforced() -> None:
    paths = app.openapi()["paths"]
    for method, path in IDEMPOTENT:
        parameters = paths[path][method.lower()].get("parameters", [])
        header = [item for item in parameters if item["name"] == "Idempotency-Key"]
        assert header and header[0]["required"] is True, f"{path} harus menandai Idempotency-Key wajib"
    for path in ("/v1/credit-checks", "/v1/discounts/calculate"):
        parameters = paths[path]["post"].get("parameters", [])
        assert not [item for item in parameters if item["name"] == "Idempotency-Key"]
