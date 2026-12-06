"""Callback PaymentStatus ke CRM, dengan antrean retry di proses API."""

from __future__ import annotations

import json
import os
import threading
import time
import httpx
from sqlalchemy import text

from shared.db import engine

DEFAULT_CRM_BASE_URL = "http://127.0.0.1:8001"
DEFAULT_SCM_BASE_URL = "http://127.0.0.1:9001"
DEFAULT_HRM_BASE_URL = "http://127.0.0.1:5000"
_TOKEN_CACHE: dict[str, tuple[str, float]] = {}


def crm_base_url() -> str:
    return os.environ.get("CRM_BASE_URL", DEFAULT_CRM_BASE_URL).rstrip("/")


def scm_base_url() -> str:
    return os.environ.get("SCM_BASE_URL", DEFAULT_SCM_BASE_URL).rstrip("/")


def hrm_base_url() -> str:
    return os.environ.get("HRM_BASE_URL", DEFAULT_HRM_BASE_URL).rstrip("/")


def _hrm_token() -> str | None:
    client_id = os.environ.get("HRM_CLIENT_ID")
    client_secret = os.environ.get("HRM_CLIENT_SECRET")
    if not client_id or not client_secret:
        return None
    cached = _TOKEN_CACHE.get("HRM")
    if cached is not None and cached[1] > time.time() + 10:
        return cached[0]
    try:
        response = httpx.post(
            f"{hrm_base_url()}/oauth/token",
            json={"client_id": client_id, "client_secret": client_secret},
            timeout=3,
        )
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    body = response.json()
    token = body.get("access_token")
    if not token:
        return None
    _TOKEN_CACHE["HRM"] = (token, time.time() + int(body.get("expires_in", 3600)))
    return token


def _allow_unauth() -> bool:
    return os.environ.get("CALLBACK_ALLOW_UNAUTHENTICATED", "0") == "1"


def _headers(target: str, key: str, request_id: str) -> dict[str, str]:
    headers = {"Idempotency-Key": key, "X-Request-ID": request_id}
    allow_unauth = _allow_unauth()
    if target == "HRM":
        token = _hrm_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        elif not allow_unauth:
            raise RuntimeError("HRM_CLIENT_ID/HRM_CLIENT_SECRET belum diisi")
    elif target == "CRM":
        api_key = os.environ.get("CRM_API_KEY")
        if api_key:
            headers["X-API-Key"] = api_key
        elif not allow_unauth:
            raise RuntimeError("CRM_API_KEY belum diisi")
    elif target == "SCM":
        api_key = os.environ.get("SCM_API_KEY")
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        elif not allow_unauth:
            raise RuntimeError("SCM_API_KEY belum diisi")
    return headers


def enqueue(
    connection,
    *,
    target: str,
    url: str,
    payload: dict,
    key: str,
    request_id: str,
    payment_id: int | None = None,
    method: str = "POST",
) -> int:
    return connection.execute(
        text(
            "INSERT INTO callback_attempts (payment_id, target, url, payload_json,"
            " idempotency_key, request_id, method)"
            " VALUES (:payment_id, :target, :url, :payload_json, :key, :request_id, :method)"
            " RETURNING id"
        ),
        {
            "payment_id": payment_id,
            "target": target,
            "url": url,
            "payload_json": json.dumps(payload, sort_keys=True),
            "key": key,
            "request_id": request_id,
            "method": method,
        },
    ).scalar_one()


def attempt(attempt_id: int) -> None:
    """Kirim satu callback; sukses → SENT, gagal → PENDING untuk retry."""
    with engine.begin() as connection:
        row = connection.execute(
            text(
                "SELECT target, url, payload_json, idempotency_key, request_id, method"
                " FROM callback_attempts"
                " WHERE id = :id AND status = 'PENDING' FOR UPDATE"
            ),
            {"id": attempt_id},
        ).first()
        if row is None:
            return
        error: str | None = None
        try:
            response = httpx.request(
                row.method,
                row.url,
                json=json.loads(row.payload_json),
                headers=_headers(row.target, row.idempotency_key, row.request_id),
                timeout=3,
            )
            if response.status_code == 401 and row.target == "HRM":
                _TOKEN_CACHE.pop("HRM", None)
            if 200 <= response.status_code < 300:
                connection.execute(
                    text(
                        "UPDATE callback_attempts SET status = 'SENT', attempts = attempts + 1,"
                        " last_error = NULL WHERE id = :id"
                    ),
                    {"id": attempt_id},
                )
                return
            error = f"HTTP {response.status_code}"
        except Exception as exc:  # jaringan mitra belum siap
            error = str(exc)

        connection.execute(
            text(
                "UPDATE callback_attempts SET attempts = attempts + 1, last_error = :error"
                " WHERE id = :id"
            ),
            {"id": attempt_id, "error": error},
        )


def retry_pending(limit: int = 20) -> int:
    with engine.connect() as connection:
        ids = connection.execute(
            text(
                "SELECT id FROM callback_attempts"
                " WHERE status = 'PENDING' ORDER BY id LIMIT :limit"
            ),
            {"limit": limit},
        ).scalars().all()
    for attempt_id in ids:
        attempt(attempt_id)
    return len(ids)


def _loop(interval: float) -> None:
    while True:
        time.sleep(interval)
        try:
            retry_pending()
        except Exception:
            pass


def start_worker() -> None:
    if os.environ.get("CALLBACK_WORKER", "1") == "0":
        return
    interval = float(os.environ.get("CALLBACK_RETRY_SECONDS", "5"))
    threading.Thread(target=_loop, args=(interval,), daemon=True).start()
