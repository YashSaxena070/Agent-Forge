"""Organizations, projects, members and invitations, including cross-tenant isolation."""

from __future__ import annotations

from conftest import Browser, new_user


def test_new_user_has_no_organizations(user: Browser) -> None:
    assert user.data(user.backend("GET", "/api/v1/organizations")) == []


def test_organization_lifecycle(user: Browser) -> None:
    org = user.data(user.backend("POST", "/api/v1/organizations", json={"name": "Leaf and Kettle", "description": "Tea"}))
    assert org["name"] == "Leaf and Kettle" and org["slug"]
    assert [o["id"] for o in user.data(user.backend("GET", "/api/v1/organizations"))] == [org["id"]]
    updated = user.data(
        user.backend("PUT", f"/api/v1/organizations/{org['id']}", json={"name": "Leaf & Kettle", "description": "Tea cafe"})
    )
    assert updated["name"] == "Leaf & Kettle"
    members = user.data(user.backend("GET", f"/api/v1/organizations/{org['id']}/members"))
    assert len(members) == 1 and members[0]["role"] == "OWNER"


def test_organization_validation(user: Browser) -> None:
    r = user.backend("POST", "/api/v1/organizations", json={"name": "x"})
    assert r.status_code == 400
    assert r.json()["validationErrors"]["name"]


def test_project_lifecycle(user: Browser, org: dict) -> None:
    base = f"/api/v1/organizations/{org['id']}/projects"
    p = user.data(user.backend("POST", base, json={"name": "Booking page", "description": "Barber bookings"}))
    assert p["organizationId"] == org["id"] and p["slug"]
    dup = user.backend("POST", base, json={"name": "Booking page"})
    assert dup.status_code == 409
    listed = user.data(user.backend("GET", base))
    items = listed["content"] if isinstance(listed, dict) and "content" in listed else listed
    assert any(x["id"] == p["id"] for x in items)
    got = user.data(user.backend("GET", f"{base}/{p['id']}"))
    assert got["name"] == "Booking page"
    upd = user.data(user.backend("PUT", f"{base}/{p['id']}", json={"name": "Booking page v2", "description": "x"}))
    assert upd["name"] == "Booking page v2"
    assert user.backend("DELETE", f"{base}/{p['id']}").status_code in (200, 204)
    assert user.backend("GET", f"{base}/{p['id']}").status_code == 404


def test_other_tenants_cannot_see_or_change_anything(user: Browser, other_user: Browser, org: dict, project: dict) -> None:
    oid, pid = org["id"], project["id"]
    for method, path, body in [
        ("GET", f"/api/v1/organizations/{oid}", None),
        ("PUT", f"/api/v1/organizations/{oid}", {"name": "Hacked"}),
        ("DELETE", f"/api/v1/organizations/{oid}", None),
        ("GET", f"/api/v1/organizations/{oid}/members", None),
        ("GET", f"/api/v1/organizations/{oid}/projects", None),
        ("GET", f"/api/v1/organizations/{oid}/projects/{pid}", None),
        ("DELETE", f"/api/v1/organizations/{oid}/projects/{pid}", None),
        ("GET", f"/api/v1/organizations/{oid}/deploy-targets", None),
        ("POST", f"/api/v1/organizations/{oid}/members/invite", {"email": other_user.email, "role": "ADMIN"}),
    ]:
        r = other_user.backend(method, path, json=body)
        assert r.status_code in (403, 404), f"{method} {path} -> {r.status_code} {r.text[:200]}"
    # and nothing changed
    assert user.data(user.backend("GET", f"/api/v1/organizations/{oid}"))["name"] == org["name"]


def test_invitation_grants_access(user: Browser, other_user: Browser, org: dict, project: dict) -> None:
    oid = org["id"]
    inv = user.data(
        user.backend("POST", f"/api/v1/organizations/{oid}/members/invite", json={"email": other_user.email, "role": "DEVELOPER"})
    )
    assert inv["status"] == "PENDING" and inv["invitationToken"]
    token = inv["invitationToken"]
    # a third person who got hold of the link cannot redeem an invitation addressed to someone else
    intruder = new_user("intruder")
    try:
        stolen = intruder.backend("POST", f"/api/v1/organizations/invitations/{token}/accept")
        assert stolen.status_code in (400, 403, 404), stolen.text
        assert intruder.backend("GET", f"/api/v1/organizations/{oid}").status_code in (403, 404)
    finally:
        intruder.close()
    accepted = other_user.backend("POST", f"/api/v1/organizations/invitations/{token}/accept")
    assert accepted.status_code in (200, 201), accepted.text
    assert other_user.data(other_user.backend("GET", f"/api/v1/organizations/{oid}"))["id"] == oid
    members = user.data(user.backend("GET", f"/api/v1/organizations/{oid}/members"))
    roles = sorted(m["role"] for m in members)
    assert roles == ["DEVELOPER", "OWNER"]
    listed = other_user.data(other_user.backend("GET", f"/api/v1/organizations/{oid}/projects"))
    items = listed["content"] if isinstance(listed, dict) and "content" in listed else listed
    assert project["id"] in [p["id"] for p in items]
    # a developer cannot delete the organization
    assert other_user.backend("DELETE", f"/api/v1/organizations/{oid}").status_code == 403
