"""Agent engine API through the web proxy: validation, isolation and error handling (no LLM calls)."""

from __future__ import annotations

import uuid

import pytest

from conftest import Browser


def test_system_info(user: Browser) -> None:
    info = user.data(user.engine("GET", "/api/v1/system/info"))
    assert info["llmProvider"] and info["llmModel"]
    assert info["sandbox"] in ("docker", "subprocess")
    assert isinstance(info["maxFixIterations"], int)


def test_runs_list_starts_empty(user: Browser) -> None:
    assert user.data(user.engine("GET", "/api/v1/runs")) == []


@pytest.mark.parametrize(
    "body, status",
    [
        ({"prompt": "too short"}, 422),
        ({"prompt": "x" * 4001}, 422),
        ({"prompt": "A website for my tea cafe", "organizationId": str(uuid.uuid4())}, 422),
        ({}, 422),
        ({"prompt": "A website for my tea cafe", "organizationId": "not-a-uuid", "projectId": "nope"}, 422),
    ],
)
def test_create_run_validation(user: Browser, body: dict, status: int) -> None:
    assert user.engine("POST", "/api/v1/runs", json=body).status_code == status


def test_cannot_start_runs_in_someone_elses_project(user: Browser, other_user: Browser, org: dict, project: dict) -> None:
    r = other_user.engine(
        "POST",
        "/api/v1/runs",
        json={"prompt": "A website for my tea cafe with a menu", "organizationId": org["id"], "projectId": project["id"]},
    )
    assert r.status_code == 403


def test_unknown_runs_are_404(user: Browser) -> None:
    rid = str(uuid.uuid4())
    for method, path in [
        ("GET", f"/api/v1/runs/{rid}"),
        ("GET", f"/api/v1/runs/{rid}/events"),
        ("GET", f"/api/v1/runs/{rid}/files"),
        ("GET", f"/api/v1/runs/{rid}/download"),
        ("POST", f"/api/v1/runs/{rid}/retry"),
        ("POST", f"/api/v1/runs/{rid}/cancel"),
        ("POST", f"/api/v1/runs/{rid}/preview"),
        ("DELETE", f"/api/v1/runs/{rid}"),
    ]:
        r = user.engine(method, path, json={} if method == "POST" else None)
        assert r.status_code == 404, f"{method} {path} -> {r.status_code}"


def test_decision_validation(user: Browser) -> None:
    r = user.engine("POST", f"/api/v1/runs/{uuid.uuid4()}/decision", json={"action": "launch-missiles"})
    assert r.status_code == 422


def test_engine_error_responses_are_json(user: Browser) -> None:
    r = user.engine("GET", "/api/v1/nope")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    r = user.engine("POST", "/api/v1/runs", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_preview_links_need_a_valid_signature(anon: Browser) -> None:
    """Previews skip the session (sandboxed frames send no cookies), so the signed token is the only key."""
    rid = str(uuid.uuid4())
    for token in (f"{rid}.9999999999.forged", "garbage", f"{rid}.1.x"):
        r = anon.http.get(f"/api/proxy/engine/api/v1/preview/{token}/")
        assert r.status_code == 404, (token, r.status_code)
        assert "sandbox" in r.headers.get("content-security-policy", "") or r.headers["content-type"].startswith("application/json")
    # previews are read-only
    assert anon.http.post(f"/api/proxy/engine/api/v1/preview/{rid}.1.x/").status_code == 405


def test_proxy_reports_json_for_engine_errors(user: Browser) -> None:
    r = user.engine("POST", f"/api/v1/runs/{uuid.uuid4()}/cancel")
    assert r.status_code == 404 and r.json()["detail"]


def test_builds_wait_for_the_users_own_model_key(user: Browser) -> None:
    """Bring your own key: with LLM_KEY_SOURCE=user (the default) nothing starts without one."""
    status = user.data(user.engine("GET", "/api/v1/llm-keys"))
    if status["source"] != "user":
        pytest.skip("this server lends its own key (LLM_KEY_SOURCE)")
    assert status["ready"] is False and status["main"] is None
    assert {p["id"] for p in status["providers"]} >= {"gemini", "groq", "nvidia"}
    r = user.engine("POST", "/api/v1/runs", json={"prompt": "A website for my tea cafe with a menu"})
    assert r.status_code == 412 and "API key" in r.json()["detail"]
    r = user.engine("PUT", "/api/v1/llm-keys/main", json={"provider": "groq", "apiKey": "gsk_not_a_real_key_000000"})
    assert r.status_code == 422  # the provider refuses it, so nothing is saved
    assert user.data(user.engine("GET", "/api/v1/llm-keys"))["main"] is None
