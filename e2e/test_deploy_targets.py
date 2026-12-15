"""Deploy targets: validation, secrets never leave the backend, internal API protection."""

from __future__ import annotations

import httpx

from conftest import BACKEND_URL, Browser

FAKE_PEM_CERT = "-----BEGIN CERTIFICATE-----\nMIIBszCCAVmgAwIBAgIUe2e\n-----END CERTIFICATE-----\n"
FAKE_PEM_KEY = "-----BEGIN PRIVATE KEY-----\nMIGHAgEAMBMGByqGSM49AgEGCCqGSM49\n-----END PRIVATE KEY-----\n"


def target_body(**overrides: str) -> dict:
    body = {
        "name": "Test VPS",
        "dockerHost": "tcp://203.0.113.10:2376",
        "publicHost": "apps.example.com",
        "tlsCaCert": FAKE_PEM_CERT,
        "tlsClientCert": FAKE_PEM_CERT,
        "tlsClientKey": FAKE_PEM_KEY,
        "registryUrl": "",
        "registryUsername": "",
        "registryPassword": "",
    }
    body.update(overrides)
    return body


def test_deploy_target_lifecycle(user: Browser, org: dict) -> None:
    base = f"/api/v1/organizations/{org['id']}/deploy-targets"
    bad = user.backend("POST", base, json=target_body(dockerHost="http://nope"))
    assert bad.status_code == 400 and "dockerHost" in bad.json()["validationErrors"]

    created = user.data(user.backend("POST", base, json=target_body()))
    for secret in ("tlsCaCert", "tlsClientCert", "tlsClientKey", "registryPassword"):
        assert secret not in created, f"{secret} leaked in the create response"
    listed = user.data(user.backend("GET", base))
    assert [t["id"] for t in listed] == [created["id"]]
    assert "tlsClientKey" not in listed[0] and listed[0]["hasRegistryCredentials"] is False

    # the engine tests the connection (and fails cleanly: 203.0.113.0/24 is a documentation range)
    check = user.data(user.engine("POST", "/api/v1/deploy-targets/check", json={"targetId": created["id"], "organizationId": org["id"]}))
    assert check["ok"] is False and check["error"]

    assert user.backend("DELETE", f"{base}/{created['id']}").status_code in (200, 204)
    assert user.data(user.backend("GET", base)) == []


def test_internal_credentials_api_needs_the_service_token(user: Browser, org: dict) -> None:
    created = user.data(user.backend("POST", f"/api/v1/organizations/{org['id']}/deploy-targets", json=target_body()))
    url = f"{BACKEND_URL}/api/v1/internal/deploy-targets/{created['id']}"
    params = {"organizationId": org["id"], "userId": "00000000-0000-0000-0000-000000000000"}
    assert httpx.get(url, params=params, timeout=15).status_code in (401, 403)
    wrong = httpx.get(url, params=params, headers={"X-Internal-Token": "x" * 40}, timeout=15)
    assert wrong.status_code in (401, 403)
    # and the browser-facing proxy never forwards to it
    assert user.backend("GET", f"/api/v1/internal/deploy-targets/{created['id']}", params=params).status_code == 404


def test_viewer_cannot_create_targets(user: Browser, other_user: Browser, org: dict) -> None:
    inv = user.data(
        user.backend("POST", f"/api/v1/organizations/{org['id']}/members/invite", json={"email": other_user.email, "role": "VIEWER"})
    )
    other_user.data(other_user.backend("POST", f"/api/v1/organizations/invitations/{inv['invitationToken']}/accept"))
    r = other_user.backend("POST", f"/api/v1/organizations/{org['id']}/deploy-targets", json=target_body())
    assert r.status_code == 403
