"""Callback PaymentStatus ke CRM, dengan antrean retry di proses API."""

from __future__ import annotations

import json
import os
import threading
import time
import httpx
from sqlalchemy import text

from shared.db import engine

DEFAULT_CRM_BASE_URL = "http://127.0.0.1:9000"
DEFAULT_SCM_BASE_URL = "http://127.0.0.1:9001"
DEFAULT_HRM_BASE_URL = "http://127.0.0.1:9002"


def crm_base_url() -> str:
    return os.environ.get("CRM_BASE_URL", DEFAULT_CRM_BASE_URL).rstrip("/")


def scm_base_url() -> str:
    return os.environ.get("SCM_BASE_URL", DEFAULT_SCM_BASE_URL).rstrip("/")


def hrm_base_url() -> str:
    return os.environ.get("HRM_BASE_URL", DEFAULT_HRM_BASE_URL).rstrip("/")


def enqueue(
    connection,
    *,
    target: str,
    url: str,
    payload: dict,
    key: str,
    request_id: str,
    payment_id: int | None = None,
) -> int:
    return connection.execute(
        text(
            "INSERT INTO callback_attempts (payment_id, target, url, payload_json,"
            " idempotency_key, request_id)"
            " VALUES (:payment_id, :target, :url, :payload_json, :key, :request_id)"
            " RETURNING id"
        ),
        {
            "payment_id": payment_id,
            "target": target,
            "url": url,
            "payload_json": json.dumps(payload, sort_keys=True),
            "key": key,
            "request_id": request_id,
        },
    ).scalar_one()


def attempt(attempt_id: int) -> None:
    """Kirim satu callback; sukses → SENT, gagal → PENDING untuk retry."""
    with engine.begin() as connection:
        row = connection.execute(
            text(
                "SELECT url, payload_json, idempotency_key, request_id FROM callback_attempts"
                " WHERE id = :id AND status = 'PENDING' FOR UPDATE"
            ),
            {"id": attempt_id},
        ).first()
        if row is None:
            return
        error: str | None = None
        try:
            response = httpx.post(
                row.url,
                json=json.loads(row.payload_json),
                headers={
                    "Idempotency-Key": row.idempotency_key,
                    "X-Request-ID": row.request_id,
                },
                timeout=3,
            )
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
