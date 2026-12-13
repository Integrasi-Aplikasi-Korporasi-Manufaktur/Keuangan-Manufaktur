"""Endpoint antrean persetujuan manual Keuangan.

Mitra yang permintaannya dijawab 202 membaca status lewat GET /v1/approvals/{id}
atau menunggu callback POST /api/v1/external/approvals/{id} di sisinya.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from features.approval import repository
from shared import events
from shared.auth import Client, _token_hash, require_scope
from shared.db import engine
from shared.errors import ApiError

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


@router.get("/v1/approvals/stream", responses={401: {"description": "Token tidak valid atau kedaluwarsa"}})
async def stream_approvals(token: str | None = Query(default=None)):
    # EventSource tidak bisa header Authorization, jadi token lewat query param.
    if not token:
        raise ApiError(401, "UNAUTHORIZED", "Token diperlukan")
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT c.scopes FROM api_tokens t"
                " JOIN api_clients c ON c.client_id = t.client_id"
                " WHERE t.token_hash = :hash AND t.expires_at > now()"
            ),
            {"hash": _token_hash(token)},
        ).first()
    if row is None or "dashboard:read" not in row.scopes.split(","):
        raise ApiError(401, "UNAUTHORIZED", "Token tidak dikenal, kedaluwarsa, atau tanpa scope dashboard:read")

    async def generate() -> AsyncIterator[str]:
        queue = events.subscribe()
        try:
            yield f"data: {json.dumps({'event': 'connected'})}\n\n"
            while True:
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ": ping\n\n"
                else:
                    yield f"data: {json.dumps(payload)}\n\n"
        finally:
            events.unsubscribe(queue)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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
