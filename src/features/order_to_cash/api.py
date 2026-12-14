"""Endpoint invoice penjualan: POST /v1/invoices."""

from __future__ import annotations

import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from features.order_to_cash.repository import (
    aging_report,
    approve_payment,
    credit_totals,
    post_credit_note,
    post_customer_advance,
    post_customer_advance_refund,
    payment_history,
    payment_obligations,
    post_invoice,
    post_payment,
)
from features.approval import service as approval
from features.order_to_cash.service import credit_decision, discount_percent, invoice_totals
from shared.auth import Client, require_scope
from shared import idempotency
from shared.errors import ApiError

router = APIRouter()

IDEMPOTENT_ERRORS = {
    400: {"description": "Header Idempotency-Key tidak ada atau payload tidak valid"},
    409: {"description": "Konflik idempotensi atau entitas sudah ada"},
    422: {"description": "Aturan bisnis gagal"},
}
REFERENCE_ERRORS = {
    **IDEMPOTENT_ERRORS,
    404: {"description": "Invoice, vendor bill, payroll, atau pembayaran tidak ada"},
}
PENDING_APPROVAL = {202: {"description": "Masuk antrean persetujuan manual Keuangan"}}


class InvoiceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1)
    quantity: int = Field(gt=0)
    unit_price_minor: int = Field(ge=0)


class InvoiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sales_order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    invoice_date: date
    term_days: int = Field(default=30, ge=0)
    items: list[InvoiceItem] = Field(min_length=1)


@router.post("/v1/invoices", status_code=201, responses={**PENDING_APPROVAL, **IDEMPOTENT_ERRORS})
def create_invoice(
    body: InvoiceRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ar:write")),
) -> JSONResponse:
    idempotency_key = idempotency.require_key(idempotency_key)

    items = [
        {
            "description": item.description,
            "quantity": item.quantity,
            "unit_price_minor": item.unit_price_minor,
            "amount_minor": item.quantity * item.unit_price_minor,
        }
        for item in body.items
    ]
    totals = invoice_totals([item["amount_minor"] for item in items])
    payload = {
        "sales_order_id": body.sales_order_id,
        "customer_id": body.customer_id,
        "invoice_date": body.invoice_date.isoformat(),
        "due_date": (body.invoice_date + timedelta(days=body.term_days)).isoformat(),
        "term_days": body.term_days,
        "items": items,
        **totals,
    }
    payload_hash = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    status, response = approval.gate(
        "INVOICE",
        args={
            "payload": payload,
            "key": idempotency_key,
            "payload_hash": payload_hash,
            "actor": client.client_id,
            "request_id": request.state.request_id,
        },
        reference=body.sales_order_id,
        amount_minor=payload["total_minor"],
        execute=lambda a: post_invoice(
            payload=a["payload"],
            key=a["key"],
            payload_hash=a["payload_hash"],
            client_id=a["actor"],
            request_id=a["request_id"],
        ),
    )
    return JSONResponse(status_code=status, content=response)


class CreditCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sales_order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    credit_limit_minor: int = Field(ge=0)
    order_amount_minor: int = Field(ge=0)


class CustomerAdvanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sales_order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    received_on: date
    amount_minor: int = Field(gt=0)


class CustomerAdvanceRefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sales_order_id: str = Field(min_length=1)
    refunded_on: date


class DiscountItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1)
    quantity: int = Field(gt=0)
    unit_price_minor: int = Field(ge=0)


class DiscountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: str = Field(min_length=1)
    customer_type: str = Field(min_length=1)
    items: list[DiscountItem] = Field(min_length=1)


@router.post("/v1/discounts/calculate", responses={400: {"description": "Payload atau product_id duplikat"}})
def calculate_discounts(
    body: DiscountRequest,
    client: Client = Depends(require_scope("ar:write")),
) -> dict[str, object]:
    product_ids = [item.product_id for item in body.items]
    if len(product_ids) != len(set(product_ids)):
        raise ApiError(400, "DUPLICATE_PRODUCT", "product_id tidak boleh duplikat")
    return {
        "items": [
            {"product_id": item.product_id, "discount_percent": discount_percent(item.quantity)}
            for item in body.items
        ]
    }


@router.post("/v1/credit-checks")
def create_credit_check(
    body: CreditCheckRequest,
    client: Client = Depends(require_scope("ar:write")),
) -> dict[str, object]:
    unpaid, advance = credit_totals(body.customer_id)
    decision = credit_decision(
        unpaid, body.order_amount_minor, advance, body.credit_limit_minor
    )
    return {
        "sales_order_id": body.sales_order_id,
        "customer_id": body.customer_id,
        "credit_limit_minor": body.credit_limit_minor,
        "order_amount_minor": body.order_amount_minor,
        "unpaid_invoices_minor": unpaid,
        "advance_available_minor": advance,
        **decision,
    }


@router.post("/v1/customer-advances", status_code=201, responses={**PENDING_APPROVAL, **IDEMPOTENT_ERRORS})
def create_customer_advance(
    body: CustomerAdvanceRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ar:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload = body.model_dump(mode="json")
    payload_hash = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    status, response = approval.gate(
        "CUSTOMER_ADVANCE",
        args={
            "payload": payload,
            "key": key,
            "payload_hash": payload_hash,
            "actor": client.client_id,
            "request_id": request.state.request_id,
        },
        reference=body.sales_order_id,
        amount_minor=body.amount_minor,
        execute=lambda a: post_customer_advance(
            payload=a["payload"],
            key=a["key"],
            payload_hash=a["payload_hash"],
            client_id=a["actor"],
            request_id=a["request_id"],
        ),
    )
    return JSONResponse(status_code=status, content=response)



@router.post("/v1/customer-advance-refunds", status_code=201, responses={**PENDING_APPROVAL, **REFERENCE_ERRORS})
def create_customer_advance_refund(
    body: CustomerAdvanceRefundRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ar:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload = body.model_dump(mode="json")
    payload_hash = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    status, response = approval.gate(
        "CUSTOMER_ADVANCE_REFUND",
        args={
            "payload": payload,
            "key": key,
            "payload_hash": payload_hash,
            "actor": client.client_id,
            "request_id": request.state.request_id,
        },
        reference=body.sales_order_id,
        amount_minor=None,
        execute=lambda a: post_customer_advance_refund(
            payload=a["payload"],
            key=a["key"],
            payload_hash=a["payload_hash"],
            client_id=a["actor"],
            request_id=a["request_id"],
        ),
    )
    return JSONResponse(status_code=status, content=response)


class CreditNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    complaint_id: str = Field(min_length=1)
    invoice_no: str = Field(min_length=1)
    issued_on: date
    amount_minor: int = Field(gt=0)


@router.post("/v1/credit-notes", status_code=201, responses={**PENDING_APPROVAL, **REFERENCE_ERRORS})
def create_credit_note(
    body: CreditNoteRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ar:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload = body.model_dump(mode="json")
    payload_hash = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    status, response = approval.gate(
        "CREDIT_NOTE",
        args={
            "payload": payload,
            "key": key,
            "payload_hash": payload_hash,
            "actor": client.client_id,
            "request_id": request.state.request_id,
        },
        reference=body.complaint_id,
        amount_minor=body.amount_minor,
        execute=lambda a: post_credit_note(
            payload=a["payload"],
            key=a["key"],
            payload_hash=a["payload_hash"],
            client_id=a["actor"],
            request_id=a["request_id"],
        ),
    )
    return JSONResponse(status_code=status, content=response)


@router.get("/v1/reports/aging")
def aging(
    as_of: date | None = Query(default=None),
    client: Client = Depends(require_scope("ar:write")),
) -> dict[str, object]:
    return aging_report((as_of or date.today()).isoformat())



@router.get("/v1/payment-obligations")
def get_payment_obligations(
    reference_type: str | None = Query(default=None),
    status: str = Query(default="available"),
    q: str | None = Query(default=None),
    sort: str = Query(default="due_date"),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return payment_obligations(
        reference_type=reference_type,
        status=status,
        q=q,
        sort=sort,
        page=page,
        per_page=per_page,
    )


@router.get("/v1/payments")
def get_payments(
    reference_type: str | None = Query(default=None),
    reference_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    sort: str = Query(default="-paid_on"),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return payment_history(
        reference_type=reference_type,
        reference_id=reference_id,
        status=status,
        q=q,
        sort=sort,
        page=page,
        per_page=per_page,
    )


class PaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference_type: str = Field(min_length=1)
    reference_id: str = Field(min_length=1)
    paid_on: date
    amount_minor: int = Field(gt=0)


@router.post("/v1/payments", status_code=201, responses=REFERENCE_ERRORS)
def create_payment(
    body: PaymentRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("internal:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload = body.model_dump(mode="json")
    payload_hash = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    status, response = post_payment(
        payload=payload,
        key=key,
        payload_hash=payload_hash,
        maker=client.client_id,
        request_id=request.state.request_id,
    )
    return JSONResponse(status_code=status, content=response)


@router.post("/v1/payments/{payment_id}/approve", responses=REFERENCE_ERRORS)
def approve(
    payment_id: int,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("internal:write")),
) -> JSONResponse:
    key = idempotency.require_key(idempotency_key)
    payload_hash = json.dumps({"payment_id": payment_id}, sort_keys=True)
    status, response = approve_payment(
        payment_id=payment_id,
        key=key,
        payload_hash=payload_hash,
        checker=client.client_id,
        request_id=request.state.request_id,
    )
    return JSONResponse(status_code=status, content=response)
