"""Endpoint antrean persetujuan manual Keuangan.

Mitra yang permintaannya dijawab 202 membaca status lewat GET /v1/approvals/{id}
atau menunggu callback POST /api/v1/external/approvals/{id} di sisinya.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from features.approval import repository
from shared.auth import Client, require_scope

router = APIRouter()

DECISION_ERRORS = {
    404: {"description": "Permintaan persetujuan tidak ada"},
    409: {"description": "Permintaan sudah diputuskan"},
    422: {"description": "Posting dokumen gagal aturan bisnis; permintaan tetap PENDING"},
}


class RejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)


@router.get("/v1/approvals")
def list_approvals(
    status: Literal["PENDING", "APPROVED", "REJECTED"] | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    client: Client = Depends(require_scope("dashboard:read")),
) -> dict[str, object]:
    return repository.list_requests(status, limit)


@router.get("/v1/approvals/{approval_id}", responses={404: {"description": "Permintaan persetujuan tidak ada"}})
def get_approval(
    approval_id: int,
    client: Client = Depends(require_scope("dashboard:read")),
) -> dict[str, object]:
    return repository.get(approval_id)


@router.post("/v1/approvals/{approval_id}/approve", responses=DECISION_ERRORS)
def approve_request(
    approval_id: int,
    request: Request,
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return repository.approve(approval_id, approver=client.client_id, request_id=request.state.request_id)


@router.post("/v1/approvals/{approval_id}/reject", responses=DECISION_ERRORS)
def reject_request(
    approval_id: int,
    body: RejectRequest,
    request: Request,
    client: Client = Depends(require_scope("internal:write")),
) -> dict[str, object]:
    return repository.reject(
        approval_id, approver=client.client_id, reason=body.reason.strip(), request_id=request.state.request_id
    )
