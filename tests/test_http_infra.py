from __future__ import annotations


def test_not_found_json_envelope(client) -> None:
    r = client.get("/no-such-path-zzz")
    assert r.status_code == 404
    body = r.json()
    assert body.get("status") is False
    assert body.get("code") == 404
    assert "message" in body
    assert "data" in body


def test_cors_preflight_permissive(client) -> None:
    r = client.options(
        "/health",
        headers={
            "Origin": "https://example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.status_code == 200
    # With allow_origin_regex=".*", CORS echoes back the request Origin
    allowed = r.headers.get("access-control-allow-origin", "")
    assert allowed in ("*", "https://example.com")
