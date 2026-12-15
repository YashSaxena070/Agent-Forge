"""Two-step sign-in (TOTP + backup codes), replay protection and lockout."""

from __future__ import annotations

import time

from conftest import Browser, next_totp, totp


def enable_mfa(user: Browser) -> tuple[str, list[str], str]:
    """Turns on TOTP for the user; returns (secret, backup_codes, code_used_to_confirm)."""
    assert user.data(user.backend("GET", "/api/v1/mfa/status"))["enabled"] is False
    setup = user.data(user.backend("POST", "/api/v1/mfa/totp/setup", json={}))
    assert setup["otpauthUrl"].startswith("otpauth://totp/") and setup["secret"]
    bad = user.backend("POST", "/api/v1/mfa/totp/confirm", json={"methodId": setup["methodId"], "code": "000000"})
    assert bad.status_code == 400
    code = totp(setup["secret"])
    confirmed = user.data(user.backend("POST", "/api/v1/mfa/totp/confirm", json={"methodId": setup["methodId"], "code": code}))
    codes = confirmed["backupCodes"]
    assert len(codes) == 10 and all(len(c) == 10 for c in codes)
    assert user.data(user.backend("GET", "/api/v1/mfa/status"))["enabled"] is True
    return setup["secret"], codes, code


def test_mfa_login_flow(user: Browser, anon: Browser) -> None:
    secret, backup, used = enable_mfa(user)

    r = anon.login(user.email)
    assert r.status_code == 401 and r.json()["error"] == "MFA_REQUIRED"
    assert anon.cookie("af_at") is None

    r = anon.login(user.email, mfa="123456" if totp(secret) != "123456" else "654321")
    assert r.status_code == 401 and r.json()["error"] == "MFA_INVALID"

    code = next_totp(secret, after=used)
    assert anon.login(user.email, mfa=code).status_code == 200
    anon.logout()

    # a code that was already accepted cannot be replayed
    replay = anon.login(user.email, mfa=code)
    assert replay.status_code == 401 and replay.json()["error"] == "MFA_INVALID"

    # each backup code works exactly once
    assert anon.login(user.email, mfa=backup[0]).status_code == 200
    anon.logout()
    assert anon.login(user.email, mfa=backup[0]).status_code == 401
    assert anon.login(user.email, mfa=backup[1].lower()).status_code == 200


def test_disable_mfa_needs_a_valid_code(user: Browser, anon: Browser) -> None:
    secret, backup, used = enable_mfa(user)
    r = user.backend("POST", "/api/v1/mfa/disable", json={"code": "000000"})
    assert r.status_code == 400
    r = user.backend("POST", "/api/v1/mfa/disable", json={"code": backup[2]})
    assert r.status_code in (200, 204), r.text
    assert user.data(user.backend("GET", "/api/v1/mfa/status"))["enabled"] is False
    assert anon.login(user.email).status_code == 200


def test_mfa_locks_after_repeated_wrong_codes(user: Browser, anon: Browser) -> None:
    secret, backup, used = enable_mfa(user)
    for _ in range(5):
        assert anon.login(user.email, mfa="000000").status_code == 401
    # locked: even a correct code is refused for the lockout period
    time.sleep(1)
    r = anon.login(user.email, mfa=backup[0])
    assert r.status_code == 401
