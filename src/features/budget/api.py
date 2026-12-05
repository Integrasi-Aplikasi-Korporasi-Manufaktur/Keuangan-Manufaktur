"""Endpoint BudgetReservation, MaterialBudgetReservation, dan sisa anggaran."""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from features.budget import repository
from shared import idempotency
from shared.auth import Client, require_any_scope, require_scope
from shared.db import engine
from shared.errors import ApiError

router = APIRouter()

RESERVATION_ERRORS = {
    400: {"description": "Header Idempotency-Key tidak ada, currency salah, atau payload tidak valid"},
    404: {"description": "Cost center tidak ada"},
    409: {"description": "Konflik idempotensi atau reservasi sudah ada"},
    422: {"description": "Anggaran tidak mencukupi"},
}


class BudgetReservationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manpower_request_id: str = Field(min_length=1)
    cost_center: str = Field(min_length=1)
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    headcount: int = Field(gt=0)
    estimated_salary_minor: int = Field(gt=0)
    currency: str = "IDR"
    request_code: str | None = None
    department_code: str | None = None
    amount_minor: int | None = Field(default=None, gt=0)
    requester_system: str | None = None
    position_title: str | None = None
    reason: str | None = None


class MaterialBudgetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    po_code: str = Field(min_length=1)
    cost_center: str = Field(min_length=1)
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    amount_minor: int = Field(gt=0)
    currency: str = "IDR"


def _currency(value: str) -> None:
    if value != "IDR":
        raise ApiError(400, "PAYLOAD_INVALID", "currency harus IDR")


def _period(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        datetime.strptime(value, "%Y-%m")
    except ValueError:
        raise ApiError(400, "PERIOD_INVALID", f"Periode {value} harus format YYYY-MM") from None
    if len(value) != 7 or value[4] != "-":
        raise ApiError(400, "PERIOD_INVALID", f"Periode {value} harus format YYYY-MM")
    return value


def _post(
    request: Request,
    key: str | None,
    payload: dict,
    hash_payload: dict,
    actor: str,
    *,
    reuse: bool = False,
):
    key = idempotency.require_key(key)
    payload_hash = json.dumps(hash_payload, sort_keys=True, separators=(",", ":"))
    with engine.begin() as connection:
        stored = idempotency.read(connection, key, payload_hash)
        if stored is not None:
            return JSONResponse(status_code=stored[0], content=stored[1])
        result = repository.reserve(
            connection,
            kind=payload["kind"],
            external_ref=payload["external_ref"],
            cost_center=payload["cost_center"],
            period=payload["period"],
            amount_minor=payload["amount_minor"],
            auto_approval_minor=payload["auto_approval_minor"],
            reuse=reuse,
        )
        response = {
            "reservation_id": result["reservation_id"],
            "kind": payload["kind"],
            "status": result["status"],
            "amount_minor": result["amount_minor"],
            "remaining_minor": result["remaining_minor"],
        }
        connection.execute(
            text(
                "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
                " VALUES (:who, :what, '{}', :after_json, :request_id)"
            ),
            {
                "who": actor,
                "what": f"budget-reservation.post {payload['external_ref']}",
                "after_json": json.dumps(response, sort_keys=True),
                "request_id": request.state.request_id,
            },
        )
        idempotency.write(connection, key, payload_hash, 201, response)
    return JSONResponse(status_code=201, content=response)


@router.post("/v1/budget-reservations", status_code=201, responses=RESERVATION_ERRORS)
def create_budget_reservation(
    body: BudgetReservationRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("payroll:write")),
):
    _currency(body.currency)
    computed = body.headcount * body.estimated_salary_minor
    if body.request_code is not None and body.request_code != body.manpower_request_id:
        raise ApiError(400, "PAYLOAD_INVALID", "request_code harus sama dengan manpower_request_id")
    if body.amount_minor is not None and body.amount_minor != computed:
        raise ApiError(400, "PAYLOAD_INVALID", "amount_minor tidak sama dengan headcount * estimated_salary_minor")
    return _post(
        request,
        idempotency_key,
        {
            "kind": "SALARY",
            "external_ref": body.manpower_request_id,
            "cost_center": body.cost_center,
            "period": body.period,
            "amount_minor": computed,
            "auto_approval_minor": 100_000_000,
        },
        body.model_dump(mode="json"),
        client.client_id,
    )


@router.post("/v1/material-budget-reservations", status_code=201, responses=RESERVATION_ERRORS)
def create_material_budget_reservation(
    body: MaterialBudgetRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    client: Client = Depends(require_scope("ap:write")),
):
    _currency(body.currency)
    return _post(
        request,
        idempotency_key,
        {
            "kind": "MATERIAL",
            "external_ref": body.po_code,
            "cost_center": body.cost_center,
            "period": body.period,
            "amount_minor": body.amount_minor,
            "auto_approval_minor": 250_000_000,
        },
        body.model_dump(mode="json"),
        client.client_id,
        reuse=True,
    )


@router.get(
    "/v1/budgets/{cost_center}/remaining",
    responses={404: {"description": "Cost center atau budget periode tidak ada"}},
)
def budget_remaining(
    cost_center: str,
    period: str | None = Query(default=None),
    client: Client = Depends(require_any_scope("payroll:write", "ap:write")),
) -> dict[str, object]:
    period = _period(period)
    with engine.connect() as connection:
        value = repository.remaining(connection, cost_center, period)
        exists = repository.cost_center_exists(connection, cost_center)
    if value is None:
        if exists:
            raise ApiError(
                404,
                "BUDGET_NOT_FOUND",
                f"Budget {cost_center} periode {period} tidak ada",
            )
        raise ApiError(404, "COST_CENTER_NOT_FOUND", f"Cost center {cost_center} tidak ada")
    response = {"cost_center": cost_center, "remaining_minor": value}
    if period is not None:
        response["period"] = period
    return response


@router.get(
    "/v1/reports/budget",
    responses={400: {"description": "Periode harus format YYYY-MM"}},
)
def budget_report(
    period: str | None = Query(default=None),
    client: Client = Depends(require_any_scope("payroll:write", "ap:write")),
) -> dict[str, object]:
    # Laporan sisa budget semua cost center hanya untuk SCM dan client internal Keuangan.
    # HRM memakai sisa per cost center (/v1/budgets/{cost_center}/remaining); CRM tidak membutuhkannya.
    if client.client_id not in {"fin-demo", "scm-kel8"}:
        raise ApiError(403, "BUDGET_REPORT_FORBIDDEN", "reports/budget hanya untuk SCM dan internal Keuangan")
    return {"budgets": repository.report(_period(period))}
