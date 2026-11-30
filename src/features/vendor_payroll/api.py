"""Endpoint SCM/AP: PO, GR, vendor bill, konsumsi, biaya produksi, debit note."""

from __future__ import annotations

import json
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from features.vendor_payroll import repository
from shared import idempotency
from shared.auth import Client, require_scope
from shared.errors import ApiError

router = APIRouter()

WRITE_ERRORS = {
    400: {"description": "Header Idempotency-Key tidak ada atau payload tidak valid"},
    409: {"description": "Konflik idempotensi atau dokumen sudah ada"},
    422: {"description": "Aturan bisnis gagal"},
}
LINKED_ERRORS = {
    **WRITE_ERRORS,
    404: {"description": "PO, GR, atau dokumen terkait tidak ada"},
}


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_code: str = Field(min_length=1)
    qty: int = Field(gt=0)
    unit_price_minor: int = Field(ge=0)


class PurchaseOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    po_code: str = Field(min_length=1)
    supplier_code: str = Field(min_length=1)
    cost_center: str = Field(min_length=1)
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    items: list[Item] = Field(min_length=1)
    currency: str = "IDR"


class GoodsReceiptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gr_code: str = Field(min_length=1)
    po_code: str = Field(min_length=1)
    items: list[Item] = Field(min_length=1)
    ownership: Literal["BUYER", "SUPPLIER"]
    currency: str = "IDR"


class VendorBillRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_invoice_no: str = Field(min_length=1)
    po_code: str = Field(min_length=1)
    gr_code: str = Field(min_length=1)
    bill_date: date
    items: list[Item] = Field(min_length=1)
    currency: str = "IDR"


class MaterialConsumptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consumption_id: str = Field(min_length=1)
    po_code: str = Field(min_length=1)
    gr_code: str = Field(min_length=1)
    item_code: str = Field(min_length=1)
    qty: int = Field(gt=0)
    unit_price_minor: int = Field(ge=0)
    consumption_date: date
    currency: str = "IDR"


class ProductionCostRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_code: str = Field(min_length=1)
    amount_minor: int = Field(gt=0)
    recorded_on: date
    currency: str = "IDR"


class VendorDebitNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    complaint_id: str = Field(min_length=1)
    supplier_code: str = Field(min_length=1)
    lot_no: str = Field(min_length=1)
    issued_on: date


def _payload(body: BaseModel) -> tuple[dict, str]:
    values = body.model_dump(mode="json")
    return values, json.dumps(values, sort_keys=True, separators=(",", ":"))


def _respond(result: tuple[int, dict]) -> JSONResponse:
    status, response = result
    return JSONResponse(status_code=status, content=response)


@router.post("/v1/purchase-orders", status_code=201, responses=WRITE_ERRORS)
def create_purchase_order(
    body: PurchaseOrderRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _respond(
        repository.post_purchase_order(
            payload=payload,
            key=key,
            payload_hash=payload_hash,
            actor=client.client_id,
            request_id=request.state.request_id,
        )
    )


@router.post("/v1/goods-receipts", status_code=201, responses=LINKED_ERRORS)
def create_goods_receipt(
    body: GoodsReceiptRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _respond(
        repository.post_goods_receipt(
            payload=payload,
            key=key,
            payload_hash=payload_hash,
            actor=client.client_id,
            request_id=request.state.request_id,
        )
    )


@router.post("/v1/vendor-bills", status_code=201, responses=LINKED_ERRORS)
def create_vendor_bill(
    body: VendorBillRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _respond(
        repository.post_vendor_bill(
            payload=payload,
            key=key,
            payload_hash=payload_hash,
            actor=client.client_id,
            request_id=request.state.request_id,
        )
    )


@router.post("/v1/material-consumptions", status_code=201, responses=LINKED_ERRORS)
def create_material_consumption(
    body: MaterialConsumptionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _respond(
        repository.post_material_consumption(
            payload=payload,
            key=key,
            payload_hash=payload_hash,
            actor=client.client_id,
            request_id=request.state.request_id,
        )
    )


@router.post("/v1/production-costs", status_code=201, responses=WRITE_ERRORS)
def create_production_cost(
    body: ProductionCostRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _respond(
        repository.post_production_cost(
            payload=payload,
            key=key,
            payload_hash=payload_hash,
            actor=client.client_id,
            request_id=request.state.request_id,
        )
    )


@router.post("/v1/vendor-debit-notes", status_code=201, responses=WRITE_ERRORS)
def create_vendor_debit_note(
    body: VendorDebitNoteRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _respond(
        repository.post_vendor_debit_note(
            payload=payload,
            key=key,
            payload_hash=payload_hash,
            actor=client.client_id,
            request_id=request.state.request_id,
        )
    )



class PayrollLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cost_center: str = Field(min_length=1)
    amount_minor: int | None = Field(default=None, ge=0)
    net_salary_minor: int | None = Field(default=None, ge=0)
    employee_code: str | None = None
    full_name: str | None = None
    department_code: str | None = None
    department_name: str | None = None
    base_salary_minor: int | None = Field(default=None, ge=0)
    fixed_allowance_minor: int | None = Field(default=None, ge=0)
    overtime_pay_minor: int | None = Field(default=None, ge=0)
    crm_commission_minor: int | None = Field(default=None, ge=0)
    tax_pph21_minor: int | None = Field(default=None, ge=0)
    bpjs_deduction_minor: int | None = Field(default=None, ge=0)
    absent_deduction_minor: int | None = Field(default=None, ge=0)
    gross_salary_minor: int | None = Field(default=None, ge=0)
    deductions_minor: int | None = Field(default=None, ge=0)
    bank_name: str | None = None
    bank_account: str | None = None


class PayrollAccrualRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payroll_run_id: str | None = None
    run_id: str | None = None
    batch_code: str | None = None
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    total_minor: int | None = Field(default=None, gt=0)
    total_net_minor: int | None = Field(default=None, gt=0)
    total_gross_minor: int | None = Field(default=None, ge=0)
    total_deductions_minor: int | None = Field(default=None, ge=0)
    total_employees: int | None = Field(default=None, ge=0)
    lines: list[PayrollLine] = Field(min_length=1)
    currency: str = "IDR"


def _payroll_payload(body: PayrollAccrualRequest) -> tuple[dict, str]:
    run_ids = {
        value
        for value in (body.payroll_run_id, body.run_id, body.batch_code)
        if value
    }
    if len(run_ids) != 1:
        raise ApiError(400, "PAYROLL_RUN_INVALID", "payroll_run_id/run_id/batch_code harus sama dan terisi")
    totals = {
        value
        for value in (body.total_minor, body.total_net_minor)
        if value is not None
    }
    if len(totals) != 1:
        raise ApiError(400, "PAYROLL_TOTAL_INVALID", "total_minor/total_net_minor harus sama dan terisi")
    aggregated: dict[str, int] = {}
    for line in body.lines:
        amounts = {
            value
            for value in (line.amount_minor, line.net_salary_minor)
            if value is not None
        }
        if len(amounts) != 1:
            raise ApiError(400, "PAYROLL_LINE_INVALID", "setiap baris butuh amount_minor atau net_salary_minor")
        aggregated[line.cost_center] = aggregated.get(line.cost_center, 0) + amounts.pop()
    payload = {
        "payroll_run_id": run_ids.pop(),
        "period": body.period,
        "total_minor": totals.pop(),
        "lines": [
            {"cost_center": cost_center, "amount_minor": amount}
            for cost_center, amount in aggregated.items()
        ],
        "currency": body.currency,
    }
    return payload, json.dumps(payload, sort_keys=True, separators=(",", ":"))


@router.post("/v1/payroll-accruals", status_code=201, responses=WRITE_ERRORS)
def create_payroll_accrual(
    body: PayrollAccrualRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("payroll:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payroll_payload(body)
    return _respond(
        repository.post_payroll_accrual(
            payload=payload,
            key=key,
            payload_hash=payload_hash,
            actor=client.client_id,
            request_id=request.state.request_id,
        )
    )


@router.get("/v1/payroll-accruals/{run_id}", responses={404: {"description": "Payroll tidak ada"}})
def payroll_accrual(
    run_id: str,
    client: Client = Depends(require_scope("payroll:write")),
) -> dict[str, object]:
    return repository.get_payroll_accrual(run_id)
