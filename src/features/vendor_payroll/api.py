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
    amount_minor: int = Field(gt=0)


class PayrollAccrualRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payroll_run_id: str = Field(min_length=1)
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    total_minor: int = Field(gt=0)
    lines: list[PayrollLine] = Field(min_length=1)
    currency: str = "IDR"


@router.post("/v1/payroll-accruals", status_code=201, responses=WRITE_ERRORS)
def create_payroll_accrual(
    body: PayrollAccrualRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("payroll:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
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
