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


# target -> (env client_id, env client_secret, client_id default, base getter)
PARTNERS = {
    "CRM": ("CRM_CLIENT_ID", "CRM_CLIENT_SECRET", "keuangan", crm_base_url),
    "SCM": ("SCM_CLIENT_ID", "SCM_CLIENT_SECRET", "keuangan", scm_base_url),
    "HRM": ("HRM_CLIENT_ID", "HRM_CLIENT_SECRET", "kel2_keuangan", hrm_base_url),
}


def _cache_key(target: str) -> str:
    return f"{target}:{PARTNERS[target][3]()}"


def _partner_token(target: str) -> str | None:
    id_env, secret_env, default_id, base_getter = PARTNERS[target]
    client_secret = os.environ.get(secret_env)
    if not client_secret:
        return None
    cached = _TOKEN_CACHE.get(_cache_key(target))
    if cached is not None and cached[1] > time.time() + 10:
        return cached[0]
    try:
        response = httpx.post(
            f"{base_getter()}/oauth/token",
            json={
                "client_id": os.environ.get(id_env) or default_id,
                "client_secret": client_secret,
                "grant_type": "client_credentials",
            },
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
    _TOKEN_CACHE[_cache_key(target)] = (token, time.time() + int(body.get("expires_in", 3600)))
    return token


def _allow_unauth() -> bool:
    return os.environ.get("CALLBACK_ALLOW_UNAUTHENTICATED", "0") == "1"


def _headers(target: str, key: str, request_id: str) -> dict[str, str]:
    headers = {"Idempotency-Key": key, "X-Request-ID": request_id}
    if target not in PARTNERS:
        return headers
    token = _partner_token(target)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    elif not _allow_unauth():
        raise RuntimeError(f"{PARTNERS[target][1]} belum diisi")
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
            payload = json.loads(row.payload_json)

            def send() -> httpx.Response:
                return httpx.request(
                    row.method,
                    row.url,
                    json=payload,
                    headers=_headers(row.target, row.idempotency_key, row.request_id),
                    timeout=3,
                )

            response = send()
            if response.status_code == 401 and row.target in PARTNERS:
                _TOKEN_CACHE.pop(_cache_key(row.target), None)
                response = send()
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
