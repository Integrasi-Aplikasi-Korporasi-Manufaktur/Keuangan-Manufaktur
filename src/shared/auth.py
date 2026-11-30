"""Token opaque per divisi: secret di-hash, token di-hash, scope per endpoint."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from sqlalchemy import text

from shared.db import engine
from shared.errors import ApiError

TOKEN_TTL_SECONDS = 3600
SCRYPT_N = 2**14


@dataclass(frozen=True)
class Client:
    client_id: str
    scopes: frozenset[str]


def _scrypt(secret: str, salt: bytes) -> bytes:
    return hashlib.scrypt(secret.encode(), salt=salt, n=SCRYPT_N, r=8, p=1)


def verify_secret(secret: str, stored: str) -> bool:
    salt_hex, hash_hex = stored.split(":", 1)
    digest = _scrypt(secret, bytes.fromhex(salt_hex)).hex()
    return hmac.compare_digest(digest, hash_hex)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(client_id: str, client_secret: str) -> dict[str, object]:
    with engine.begin() as connection:
        row = connection.execute(
            text("SELECT secret_hash, scopes FROM api_clients WHERE client_id = :id"),
            {"id": client_id},
        ).first()
        if row is None or not verify_secret(client_secret, row.secret_hash):
            raise ApiError(401, "UNAUTHORIZED", "Client demo tidak dikenal")
        token = secrets.token_urlsafe(32)
        connection.execute(
            text(
                "INSERT INTO api_tokens (token_hash, client_id, expires_at)"
                " VALUES (:hash, :id, :expires_at)"
            ),
            {
                "hash": _token_hash(token),
                "id": client_id,
                "expires_at": datetime.now(timezone.utc) + timedelta(seconds=TOKEN_TTL_SECONDS),
            },
        )
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": TOKEN_TTL_SECONDS,
        "scope": row.scopes,
    }


def _client(request: Request) -> Client:
    authorization = request.headers.get("Authorization", "")
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise ApiError(401, "UNAUTHORIZED", "Bearer token tidak valid")
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT c.client_id, c.scopes FROM api_tokens t"
                    " JOIN api_clients c ON c.client_id = t.client_id"
                    " WHERE t.token_hash = :hash AND t.expires_at > now()"
                ),
                {"hash": _token_hash(token)},
            ).first()
        if row is None:
            raise ApiError(401, "UNAUTHORIZED", "Token tidak dikenal atau kedaluwarsa")
        return Client(row.client_id, frozenset(row.scopes.split(",")))

    api_key = request.headers.get("X-API-Key")
    if api_key:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT name, scopes FROM api_keys"
                    " WHERE key_hash = :hash AND active"
                ),
                {"hash": _token_hash(api_key)},
            ).first()
        if row is None:
            raise ApiError(401, "UNAUTHORIZED", "API key tidak dikenal atau nonaktif")
        return Client(f"api-key:{row.name}", frozenset(row.scopes.split(",")))

    raise ApiError(401, "UNAUTHORIZED", "Bearer token atau X-API-Key diperlukan")


def require_scope(scope: str):
    def dependency(client: Client = Depends(_client)) -> Client:
        if scope not in client.scopes:
            raise ApiError(403, "FORBIDDEN", f"Token tidak punya scope {scope}")
        return client

    return dependency


def require_any_scope(*scopes: str):
    def dependency(client: Client = Depends(_client)) -> Client:
        if not client.scopes.intersection(scopes):
            raise ApiError(403, "FORBIDDEN", f"Token tidak punya scope {', '.join(scopes)}")
        return client

    return dependency
