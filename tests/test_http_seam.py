"""Seam HTTP terhadap PostgreSQL nyata: health check, OpenAPI, dan error envelope."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthz_hits_postgres() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    assert response.headers["X-Request-ID"]


def test_request_id_is_echoed() -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "test-request-id"})
    assert response.headers["X-Request-ID"] == "test-request-id"


def test_unknown_route_uses_envelope() -> None:
    response = client.get("/v1/tidak-ada")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "NOT_FOUND"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_api_path_with_wrong_method_is_405() -> None:
    response = client.post("/v1/reports/aging")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    unknown = client.delete("/bukan-api")
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "NOT_FOUND"


def test_openapi_exposes_healthz() -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/healthz" in response.json()["paths"]


def test_trailing_slash_api_path_is_not_spa() -> None:
    response = client.get("/healthz/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
