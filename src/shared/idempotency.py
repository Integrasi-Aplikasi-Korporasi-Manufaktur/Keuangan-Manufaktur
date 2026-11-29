"""Idempotency key: response tersimpan dan konflik payload."""

from __future__ import annotations

import json

from sqlalchemy import text

from shared.errors import ApiError


def require_key(value: str | None) -> str:
    if not value or not value.strip():
        raise ApiError(400, "IDEMPOTENCY_KEY_REQUIRED", "Header Idempotency-Key wajib diisi")
    return value


def read(connection, key: str, payload_hash: str) -> tuple[int, dict] | None:
    row = connection.execute(
        text("SELECT payload_hash, status_code, response_json FROM idempotency_keys WHERE key = :key"),
        {"key": key},
    ).first()
    if row is None:
        return None
    if row.payload_hash != payload_hash:
        raise ApiError(
            409,
            "IDEMPOTENCY_CONFLICT",
            "Idempotency-Key yang sama dipakai dengan payload berbeda",
        )
    return int(row.status_code), json.loads(row.response_json)


def write(connection, key: str, payload_hash: str, status_code: int, response: dict) -> None:
    connection.execute(
        text(
            "INSERT INTO idempotency_keys (key, payload_hash, status_code, response_json)"
            " VALUES (:key, :payload_hash, :status_code, :response_json)"
        ),
        {
            "key": key,
            "payload_hash": payload_hash,
            "status_code": status_code,
            "response_json": json.dumps(response, sort_keys=True),
        },
    )
