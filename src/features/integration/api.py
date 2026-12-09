"""Proxy baca data mitra untuk halaman Integrasi dashboard.

Endpoint ini read-only dan memakai kredensial server, bukan kredensial browser.
Kegagalan satu mitra dikembalikan di body (``sections``), bukan sebagai 5xx.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from features.integration import service
from shared.auth import Client, require_scope

router = APIRouter()


@router.get(
    "/v1/integration/crm",
    responses={200: {"description": "Data CRM; kegagalan mitra ada di sections"}},
)
def integration_crm(client: Client = Depends(require_scope("dashboard:read"))) -> dict[str, object]:
    return service.crm_snapshot()


@router.get(
    "/v1/integration/hrm",
    responses={200: {"description": "Data HRM; kegagalan mitra ada di sections"}},
)
def integration_hrm(client: Client = Depends(require_scope("dashboard:read"))) -> dict[str, object]:
    return service.hrm_snapshot()


@router.get(
    "/v1/integration/scm",
    responses={200: {"description": "Data SCM live dan cermin di DB Keuangan"}},
)
def integration_scm(client: Client = Depends(require_scope("dashboard:read"))) -> dict[str, object]:
    return service.scm_snapshot()
