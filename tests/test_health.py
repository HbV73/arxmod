from __future__ import annotations

from fastapi.testclient import TestClient

from api_server import app


def test_health(mysql_available) -> None:
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body.get("status") is True
    assert body.get("code") == 200
    data = body.get("data") or {}
    assert data.get("db") in ("ok", "error", "unknown")
    assert "X-API-Version" in r.headers
    assert r.headers.get("X-API-Version") == "v1"


def test_request_id_header(mysql_available) -> None:
    with TestClient(app) as client:
        r = client.get("/health")
    assert "X-Request-Id" in r.headers
