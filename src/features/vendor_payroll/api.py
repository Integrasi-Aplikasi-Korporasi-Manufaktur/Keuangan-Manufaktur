"""Endpoint SCM/AP: PO, GR, vendor bill, konsumsi, biaya produksi, debit note."""

from __future__ import annotations

import json
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from features.approval import service as approval
from features.vendor_payroll import repository
from features.vendor_payroll.service import ppn_minor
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
    # Opsional: nama bahan dari master SCM, hanya untuk tampilan rincian di Persetujuan.
    item_name: str | None = Field(default=None, max_length=200)
    qty: int = Field(gt=0)
    unit_price_minor: int = Field(ge=0)


class IdrRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("currency", check_fields=False)
    @classmethod
    def _idr_currency(cls, value: str) -> str:
        if value != "IDR":
            raise ValueError("currency harus IDR")
        return value


class PurchaseOrderRequest(IdrRequest):

    po_code: str = Field(min_length=1)
    supplier_code: str = Field(min_length=1)
    cost_center: str = Field(min_length=1)
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    items: list[Item] = Field(min_length=1)
    currency: str = "IDR"


class GoodsReceiptRequest(IdrRequest):

    gr_code: str = Field(min_length=1)
    po_code: str = Field(min_length=1)
    items: list[Item] = Field(min_length=1)
    ownership: Literal["BUYER", "SUPPLIER"]
    currency: str = "IDR"


class VendorBillRequest(IdrRequest):

    supplier_invoice_no: str = Field(min_length=1)
    po_code: str = Field(min_length=1)
    gr_code: str = Field(min_length=1)
    bill_date: date
    items: list[Item] = Field(min_length=1)
    currency: str = "IDR"


class MaterialConsumptionRequest(IdrRequest):

    consumption_id: str = Field(min_length=1)
    po_code: str = Field(min_length=1)
    gr_code: str = Field(min_length=1)
    item_code: str = Field(min_length=1)
    item_name: str | None = Field(default=None, max_length=200)
    qty: int = Field(gt=0)
    unit_price_minor: int = Field(ge=0)
    consumption_date: date
    currency: str = "IDR"


class ProductionCostRequest(IdrRequest):

    order_code: str = Field(min_length=1)
    amount_minor: int = Field(gt=0)
    recorded_on: date
    currency: str = "IDR"


class VendorDebitNoteRequest(IdrRequest):

    complaint_id: str = Field(min_length=1)
    supplier_code: str = Field(min_length=1)
    lot_no: str = Field(min_length=1)
    issued_on: date
    currency: str = "IDR"


def _payload(body: BaseModel) -> tuple[dict, str]:
    # exclude_none: item_name opsional; payload lama tanpa nama tetap sama persis (hash idempotensi tidak berubah).
    values = body.model_dump(mode="json", exclude_none=True)
    return values, json.dumps(values, sort_keys=True, separators=(",", ":"))


def _respond(result: tuple[int, dict]) -> JSONResponse:
    status, response = result
    return JSONResponse(status_code=status, content=response)


def _gated(kind: str, post, *, payload: dict, key: str, payload_hash: str, actor: str,
           request_id: str, reference: str, amount_minor: int | None) -> JSONResponse:
    args = {
        "payload": payload,
        "key": key,
        "payload_hash": payload_hash,
        "actor": actor,
        "request_id": request_id,
    }
    return _respond(
        approval.gate(kind, args=args, reference=reference, amount_minor=amount_minor, execute=lambda a: post(**a))
    )


PENDING_APPROVAL = {202: {"description": "Masuk antrean persetujuan manual Keuangan"}}


@router.post("/v1/purchase-orders", status_code=201, responses={**PENDING_APPROVAL, **LINKED_ERRORS})
def create_purchase_order(
    body: PurchaseOrderRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _gated(
        "PURCHASE_ORDER",
        repository.post_purchase_order,
        payload=payload,
        key=key,
        payload_hash=payload_hash,
        actor=client.client_id,
        request_id=request.state.request_id,
        reference=payload["po_code"],
        amount_minor=sum(item["qty"] * item["unit_price_minor"] for item in payload["items"]),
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


@router.post("/v1/vendor-bills", status_code=201, responses={**PENDING_APPROVAL, **LINKED_ERRORS})
def create_vendor_bill(
    body: VendorBillRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _gated(
        "VENDOR_BILL",
        repository.post_vendor_bill,
        payload=payload,
        key=key,
        payload_hash=payload_hash,
        actor=client.client_id,
        request_id=request.state.request_id,
        reference=payload["supplier_invoice_no"],
        amount_minor=sum(item["qty"] * item["unit_price_minor"] for item in payload["items"]),
    )


@router.post("/v1/material-consumptions", status_code=201, responses={**PENDING_APPROVAL, **LINKED_ERRORS})
def create_material_consumption(
    body: MaterialConsumptionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    amount = payload["qty"] * payload["unit_price_minor"]
    return _gated(
        "MATERIAL_CONSUMPTION",
        repository.post_material_consumption,
        payload=payload,
        key=key,
        payload_hash=payload_hash,
        actor=client.client_id,
        request_id=request.state.request_id,
        reference=payload["consumption_id"],
        amount_minor=amount + ppn_minor(amount),
    )


@router.post("/v1/production-costs", status_code=201, responses={**PENDING_APPROVAL, **WRITE_ERRORS})
def create_production_cost(
    body: ProductionCostRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    return _gated(
        "PRODUCTION_COST",
        repository.post_production_cost,
        payload=payload,
        key=key,
        payload_hash=payload_hash,
        actor=client.client_id,
        request_id=request.state.request_id,
        reference=payload["order_code"],
        amount_minor=payload["amount_minor"],
    )


@router.post("/v1/vendor-debit-notes", status_code=201, responses={**PENDING_APPROVAL, **WRITE_ERRORS})
def create_vendor_debit_note(
    body: VendorDebitNoteRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payload(body)
    # Cek prasyarat sebelum gerbang: permintaan tanpa credit note CRM tidak boleh masuk antrean.
    total = repository.credit_note_total(payload["complaint_id"])
    if total is None:
        raise ApiError(
            422,
            "COMPLAINT_NOT_APPROVED",
            f"Komplain {payload['complaint_id']} belum punya credit note CRM",
        )
    return _gated(
        "VENDOR_DEBIT_NOTE",
        repository.post_vendor_debit_note,
        payload=payload,
        key=key,
        payload_hash=payload_hash,
        actor=client.client_id,
        request_id=request.state.request_id,
        reference=payload["complaint_id"],
        amount_minor=total,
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


class PayrollAccrualRequest(IdrRequest):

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
    totals = [
        value
        for value in (body.total_minor, body.total_net_minor)
        if value is not None
    ]
    if not totals:
        raise ApiError(400, "PAYROLL_TOTAL_INVALID", "total_minor/total_net_minor harus terisi")
    if len(set(totals)) > 1:
        raise ApiError(400, "PAYROLL_TOTAL_INVALID", "total_minor dan total_net_minor harus sama bila keduanya dikirim")

    aggregated: dict[str, dict[str, int]] = {}
    for line in body.lines:
        amounts = [
            value
            for value in (line.amount_minor, line.net_salary_minor)
            if value is not None
        ]
        if not amounts:
            raise ApiError(400, "PAYROLL_LINE_INVALID", "setiap baris butuh amount_minor atau net_salary_minor")
        if len(set(amounts)) > 1:
            raise ApiError(400, "PAYROLL_LINE_INVALID", "amount_minor dan net_salary_minor harus sama bila keduanya diisi")
        net = amounts[0]
        if net <= 0:
            raise ApiError(400, "PAYROLL_LINE_INVALID", "net_salary_minor/amount_minor harus > 0")
        tax = line.tax_pph21_minor or 0
        bpjs = line.bpjs_deduction_minor or 0
        other = line.absent_deduction_minor or 0
        gross = line.gross_salary_minor
        if gross is None:
            gross = net + tax + bpjs + other
        if gross != net + tax + bpjs + other:
            raise ApiError(
                400,
                "PAYROLL_COMPONENT_MISMATCH",
                "gross_salary_minor harus sama dengan net + PPh 21 + BPJS + potongan absen",
            )
        item = aggregated.setdefault(
            line.cost_center,
            {"amount_minor": 0, "gross_minor": 0, "pph21_minor": 0, "bpjs_minor": 0, "absent_minor": 0},
        )
        item["amount_minor"] += net
        item["gross_minor"] += gross - other  # beban gaji diakui sebesar bruto setelah potongan absen
        item["pph21_minor"] += tax
        item["bpjs_minor"] += bpjs
        item["absent_minor"] += other

    total = totals[0]
    net_total = sum(item["amount_minor"] for item in aggregated.values())
    gross_total = sum(item["gross_minor"] for item in aggregated.values())  # beban gaji setelah potongan absen
    pph21_total = sum(item["pph21_minor"] for item in aggregated.values())
    bpjs_total = sum(item["bpjs_minor"] for item in aggregated.values())
    absent_total = sum(item["absent_minor"] for item in aggregated.values())
    if total != net_total:
        raise ApiError(
            422,
            "PAYROLL_TOTAL_MISMATCH",
            f"Jumlah baris {net_total} != total {total}",
        )
    if body.total_gross_minor is not None and body.total_gross_minor != gross_total + absent_total:
        raise ApiError(
            400,
            "PAYROLL_GROSS_MISMATCH",
            f"Total gross {gross_total + absent_total} != {body.total_gross_minor}",
        )
    if (
        body.total_deductions_minor is not None
        and body.total_deductions_minor != pph21_total + bpjs_total + absent_total
    ):
        raise ApiError(
            400,
            "PAYROLL_DEDUCTION_MISMATCH",
            f"Total potongan {pph21_total + bpjs_total + absent_total} != {body.total_deductions_minor}",
        )

    payload = {
        "payroll_run_id": run_ids.pop(),
        "period": body.period,
        "total_minor": net_total,
        "gross_minor": gross_total,
        "pph21_minor": pph21_total,
        "bpjs_minor": bpjs_total,
        "lines": [
            {"cost_center": cost_center, **item}
            for cost_center, item in aggregated.items()
        ],
        "currency": body.currency,
    }
    return payload, json.dumps(
        body.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    )


@router.post("/v1/payroll-accruals", status_code=201, responses={**PENDING_APPROVAL, **WRITE_ERRORS})
def create_payroll_accrual(
    body: PayrollAccrualRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("payroll:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload, payload_hash = _payroll_payload(body)
    return _gated(
        "PAYROLL_ACCRUAL",
        repository.post_payroll_accrual,
        payload=payload,
        key=key,
        payload_hash=payload_hash,
        actor=client.client_id,
        request_id=request.state.request_id,
        reference=payload["payroll_run_id"],
        amount_minor=payload["total_minor"],
    )


@router.get("/v1/payroll-accruals/{run_id}", responses={404: {"description": "Payroll tidak ada"}})
def payroll_accrual(
    run_id: str,
    client: Client = Depends(require_scope("payroll:write")),
) -> dict[str, object]:
    return repository.get_payroll_accrual(run_id)
