"""SSE stream persetujuan: token via query param dan registry events."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.main import app
from shared import events

client = TestClient(app)


def test_stream_without_token_is_401() -> None:
    assert client.get("/v1/approvals/stream").status_code == 401


def test_stream_with_unknown_token_is_401() -> None:
    assert client.get("/v1/approvals/stream", params={"token": "tidak-dikenal"}).status_code == 401


def test_registry_delivers_published_event() -> None:
    async def scenario() -> dict:
        queue = events.subscribe()
        try:
            events.publish("payment.updated", {"payment_id": 7, "status": "PAID"})
            return await asyncio.wait_for(queue.get(), timeout=2)
        finally:
            events.unsubscribe(queue)

    assert asyncio.run(scenario()) == {"event": "payment.updated", "payment_id": 7, "status": "PAID"}
