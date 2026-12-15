"""Registration, sign-in, session refresh/rotation, logout and brute-force protection."""

from __future__ import annotations

import httpx

from conftest import BACKEND_URL, PASSWORD, Browser, unique_email


def test_register_sets_httponly_session_cookies(anon: Browser) -> None:
    r = anon.register("Asha Rao", unique_email("reg"))
    assert r.status_code == 200 and r.json() == {"ok": True}
    cookies = r.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("af_at="))
    refresh = next(c for c in cookies if c.startswith("af_rt="))
    for c in (access, refresh):
        assert "HttpOnly" in c
        assert "Path=/" in c
    assert "samesite=lax" in access.lower()
    assert "samesite=strict" in refresh.lower()
    me = anon.data(anon.backend("GET", "/api/v1/auth/me"))
    assert me["fullName"] == "Asha Rao"
    assert "password" not in me


def test_register_validation(anon: Browser) -> None:
    r = anon.register("Al", unique_email("short"), "short")
    assert r.status_code == 400
    message = r.json()["message"].lower()
    assert "size" in message or "between" in message or "characters" in message


def test_register_duplicate_email(user: Browser, anon: Browser) -> None:
    r = anon.register("Someone Else", user.email)
    assert r.status_code == 409
    assert "already" in r.json()["message"].lower()


def test_login_wrong_password_and_unknown_email_look_the_same(user: Browser, anon: Browser) -> None:
    wrong = anon.login(user.email, "not-the-password")
    unknown = anon.login(unique_email("nobody"), "not-the-password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["message"] == unknown.json()["message"]
    assert anon.cookie("af_at") is None


def test_login_and_me(user: Browser, anon: Browser) -> None:
    r = anon.login(user.email)
    assert r.status_code == 200
    me = anon.data(anon.backend("GET", "/api/v1/auth/me"))
    assert me["email"] == user.email


def test_unauthenticated_api_calls_are_rejected(anon: Browser) -> None:
    assert anon.backend("GET", "/api/v1/auth/me").status_code == 401
    assert anon.engine("GET", "/api/v1/runs").status_code == 401


def test_expired_access_cookie_is_refreshed_and_rotated(user: Browser) -> None:
    old_refresh = user.cookie("af_rt")
    user.http.cookies.delete("af_at")
    r = user.backend("GET", "/api/v1/auth/me")
    assert r.status_code == 200
    new_refresh = user.cookie("af_rt")
    assert user.cookie("af_at") and new_refresh and new_refresh != old_refresh

    # replaying the rotated-out refresh token is detected and revokes every session of the user
    replay = httpx.post(f"{BACKEND_URL}/api/v1/auth/refresh", json={"refreshToken": old_refresh}, timeout=15)
    assert replay.status_code == 401
    again = httpx.post(f"{BACKEND_URL}/api/v1/auth/refresh", json={"refreshToken": new_refresh}, timeout=15)
    assert again.status_code == 401


def test_logout_revokes_the_session(user: Browser) -> None:
    refresh = user.cookie("af_rt")
    r = user.logout()
    assert r.status_code == 200
    assert user.cookie("af_at") is None and user.cookie("af_rt") is None
    assert user.backend("GET", "/api/v1/auth/me").status_code == 401
    r = httpx.post(f"{BACKEND_URL}/api/v1/auth/refresh", json={"refreshToken": refresh}, timeout=15)
    assert r.status_code == 401


def test_sessions_list(user: Browser) -> None:
    sessions = user.data(user.backend("GET", "/api/v1/auth/sessions"))
    assert len(sessions) >= 1


def test_password_guessing_is_throttled(user: Browser, anon: Browser) -> None:
    statuses = [anon.login(user.email, f"wrong-{i}").status_code for i in range(12)]
    assert 429 in statuses, statuses
    blocked = anon.login(user.email, "wrong-again")
    assert blocked.status_code == 429
    assert "try again" in blocked.json()["message"].lower()
    # the right password is also refused while the account is cooling down
    assert anon.login(user.email, PASSWORD).status_code == 429
