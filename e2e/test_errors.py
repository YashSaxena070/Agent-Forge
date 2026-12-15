"""Malformed requests get clear 4xx answers, never a 500."""

from __future__ import annotations

import uuid

from conftest import Browser


def test_backend_bad_requests_are_4xx(user: Browser, org: dict) -> None:
    cases = [
        # malformed JSON body
        ("POST", "/api/v1/organizations", {"content": b"{oops", "headers": {"content-type": "application/json"}}, 400),
        # not a UUID in the path
        ("GET", "/api/v1/organizations/not-a-uuid", {}, 400),
        # unknown route
        ("GET", "/api/v1/this-does-not-exist", {}, 404),
        # wrong method
        ("PATCH", "/api/v1/auth/me", {}, 405),
        # unknown organization
        ("GET", f"/api/v1/organizations/{uuid.uuid4()}", {}, (403, 404)),
        # invalid enum value
        ("POST", f"/api/v1/organizations/{org['id']}/members/invite", {"json": {"email": "a@b.co", "role": "EMPEROR"}}, 400),
    ]
    for method, path, kw, expected in cases:
        r = user.backend(method, path, **kw)
        allowed = expected if isinstance(expected, tuple) else (expected,)
        assert r.status_code in allowed, f"{method} {path} -> {r.status_code}: {r.text[:300]}"
        body = r.json()
        assert body["success"] is False and body["message"], body
        assert "Exception" not in body["message"] and "org.springframework" not in r.text


def test_login_with_malformed_body(anon: Browser) -> None:
    r = anon.http.post("/api/auth/login", content=b"not json", headers={"content-type": "application/json"})
    assert r.status_code in (400, 401)
    assert r.json()["message"]
