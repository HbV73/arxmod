from __future__ import annotations

from fastapi.testclient import TestClient

from api_server import app


def test_not_found_json_envelope() -> None:
    with TestClient(app) as client:
        r = client.get("/no-such-path-zzz")
    assert r.status_code == 404
    body = r.json()
    assert body.get("status") is False
    assert body.get("code") == 404
    assert "message" in body
    assert "data" in body


def test_cors_preflight_permissive() -> None:
    with TestClient(app) as client:
        r = client.options(
            "/health",
            headers={
                "Origin": "https://example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == "*"
