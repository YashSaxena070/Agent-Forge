"""End-to-end tests against a running AgentForge stack (docker compose up -d).

Everything goes through the Next.js backend-for-frontend on :3000, exactly like the browser:
cookies hold the session, /api/proxy/{backend,engine}/... forwards to the services.

    pip install -r e2e/requirements.txt
    pytest e2e                      # fast suite (no LLM calls)
    E2E_REAL_RUN=1 pytest e2e -k full_run   # builds and deploys a real app with your LLM
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import struct
import time
import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:3000").rstrip("/")
# The backend is bound to 127.0.0.1 by docker compose; used only for checks the BFF must not allow.
BACKEND_URL = os.environ.get("E2E_BACKEND_URL", "http://127.0.0.1:8080").rstrip("/")
ENGINE_URL = os.environ.get("E2E_ENGINE_URL", "http://127.0.0.1:8000").rstrip("/")
PASSWORD = "Forge-Test-2026!"


def totp(secret_b32: str, at: float | None = None, step: int = 30, digits: int = 6) -> str:
    """RFC 6238 TOTP, the same algorithm authenticator apps use."""
    key = base64.b32decode(secret_b32.upper() + "=" * (-len(secret_b32) % 8))
    counter = int((at if at is not None else time.time()) // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 10**digits
    return str(code).zfill(digits)


def next_totp(secret_b32: str, after: str | None = None) -> str:
    """A code from a fresh 30 s window (servers reject a code that was already used)."""
    code = totp(secret_b32)
    while code == after:
        time.sleep(1)
        code = totp(secret_b32)
    return code


class Browser:
    """A cookie-keeping HTTP client that behaves like one signed-in browser tab."""

    def __init__(self) -> None:
        self.http = httpx.Client(base_url=BASE_URL, follow_redirects=False, timeout=60)
        self.email = ""
        self.name = ""

    def close(self) -> None:
        self.http.close()

    # raw BFF endpoints
    def register(self, name: str, email: str, password: str = PASSWORD) -> httpx.Response:
        return self.http.post("/api/auth/register", json={"fullName": name, "email": email, "password": password})

    def login(self, email: str, password: str = PASSWORD, mfa: str | None = None) -> httpx.Response:
        return self.http.post("/api/auth/login", json={"email": email, "password": password, "mfaCode": mfa})

    def logout(self) -> httpx.Response:
        return self.http.post("/api/auth/logout")

    # proxied service calls
    def backend(self, method: str, path: str, **kw: Any) -> httpx.Response:
        return self.http.request(method, f"/api/proxy/backend{path}", **kw)

    def engine(self, method: str, path: str, **kw: Any) -> httpx.Response:
        return self.http.request(method, f"/api/proxy/engine{path}", **kw)

    def data(self, r: httpx.Response, status: int | tuple[int, ...] = (200, 201)) -> Any:
        """Unwrap the Spring `{success, message, data}` envelope after checking the status."""
        expected = (status,) if isinstance(status, int) else status
        assert r.status_code in expected, f"{r.request.method} {r.request.url} -> {r.status_code}: {r.text[:500]}"
        body = r.json() if r.content else None
        return body.get("data") if isinstance(body, dict) and "data" in body else body

    def cookie(self, name: str) -> str | None:
        return self.http.cookies.get(name)


def unique_email(tag: str) -> str:
    return f"e2e-{tag}-{uuid.uuid4().hex[:10]}@example.com"


def new_user(tag: str = "user") -> Browser:
    b = Browser()
    b.email = unique_email(tag)
    b.name = f"E2E {tag.title()} Tester"
    r = b.register(b.name, b.email)
    assert r.status_code == 200 and r.json().get("ok"), r.text
    return b


@pytest.fixture(scope="session", autouse=True)
def stack_is_up() -> None:
    try:
        r = httpx.get(f"{BASE_URL}/login", timeout=10)
    except httpx.HTTPError as exc:  # pragma: no cover - environment problem
        pytest.exit(f"AgentForge is not reachable at {BASE_URL}: {exc}. Start it with: docker compose up -d", 2)
    if r.status_code != 200:  # pragma: no cover
        pytest.exit(f"{BASE_URL}/login returned {r.status_code}", 2)


@pytest.fixture
def user() -> Iterator[Browser]:
    b = new_user("owner")
    yield b
    b.close()


@pytest.fixture
def other_user() -> Iterator[Browser]:
    b = new_user("other")
    yield b
    b.close()


@pytest.fixture
def anon() -> Iterator[Browser]:
    b = Browser()
    yield b
    b.close()


def ensure_model_key(user: Browser) -> None:
    """Bring your own key: a user needs a model key before a build starts.

    Saves E2E_LLM_PROVIDER / E2E_LLM_API_KEY (optional E2E_LLM_MODEL) for this user, or skips the test
    when the server has no key to lend (LLM_KEY_SOURCE=either/server) and none is given.
    """
    status = user.engine("GET", "/api/v1/llm-keys").json()
    if status.get("ready"):
        return
    provider, key = os.environ.get("E2E_LLM_PROVIDER"), os.environ.get("E2E_LLM_API_KEY")
    if not (provider and key):
        pytest.skip("set E2E_LLM_PROVIDER and E2E_LLM_API_KEY to start builds with your own key")
    body = {"provider": provider, "apiKey": key, "model": os.environ.get("E2E_LLM_MODEL") or None}
    user.data(user.engine("PUT", "/api/v1/llm-keys/main", json=body))


@pytest.fixture
def org(user: Browser) -> dict:
    return user.data(user.backend("POST", "/api/v1/organizations", json={"name": f"E2E Org {uuid.uuid4().hex[:6]}"}))


@pytest.fixture
def project(user: Browser, org: dict) -> dict:
    return user.data(
        user.backend(
            "POST",
            f"/api/v1/organizations/{org['id']}/projects",
            json={"name": f"Tea cafe {uuid.uuid4().hex[:6]}", "description": "e2e"},
        )
    )
