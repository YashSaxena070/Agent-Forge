"""Pages, routing guards and HTTP security headers of the web app."""

from __future__ import annotations

import pytest

from conftest import Browser


@pytest.mark.parametrize("path", ["/", "/login", "/register"])
def test_public_pages_render(anon: Browser, path: str) -> None:
    r = anon.http.get(path)
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "AgentForge" in r.text


@pytest.mark.parametrize("path", ["/dashboard", "/apps/new", "/settings", "/runs/00000000-0000-0000-0000-000000000000"])
def test_app_pages_require_sign_in(anon: Browser, path: str) -> None:
    r = anon.http.get(path)
    assert r.status_code in (302, 307)
    assert r.headers["location"].startswith("/login?next=")


def test_signed_in_users_skip_the_landing_page(user: Browser) -> None:
    for path in ("/", "/login", "/register"):
        r = user.http.get(path)
        assert r.status_code in (302, 307), path
        assert r.headers["location"].endswith("/dashboard")
    assert user.http.get("/dashboard").status_code == 200


def test_security_headers(anon: Browser) -> None:
    r = anon.http.get("/login")
    h = r.headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "x-powered-by" not in h
    csp = h.get("content-security-policy", "")
    for directive in ("default-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'"):
        assert directive in csp, f"CSP is missing {directive!r}: {csp}"


def test_unknown_page_is_404(user: Browser) -> None:
    assert user.http.get("/definitely-not-a-page").status_code == 404


def test_proxy_refuses_unknown_services_and_internal_api(user: Browser) -> None:
    assert user.http.get("/api/proxy/postgres/anything").status_code == 404
    r = user.backend("GET", "/api/v1/internal/deploy-targets/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404
    # metrics, actuator and API docs stay on the private network (Prometheus reads them directly)
    for service, path in (("engine", "/metrics"), ("backend", "/actuator/prometheus"), ("engine", "/docs"),
                          ("backend", "/actuator/health")):
        assert user.http.get(f"/api/proxy/{service}{path}").status_code == 404, (service, path)
