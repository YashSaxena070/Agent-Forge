"""The web app in a real browser (Chromium via Playwright).

Catches what HTTP-level tests cannot: a CSP that blocks the app's own scripts, pages that never
hydrate, client-side crashes, and broken interactions. Screenshots go to E2E_SCREENSHOTS
(default: <tmp>/agentforge-e2e-shots).
"""

from __future__ import annotations

import os
import re
import uuid

import pytest

from conftest import PASSWORD, Browser, ensure_model_key
from ui import browser_page, shot


def _hydrated(page) -> None:
    """framer-motion renders entrance animations with opacity 0 on the server; they only reach 1 once
    React has hydrated, i.e. once the app's scripts were allowed to run."""
    page.wait_for_function(
        "() => [...document.querySelectorAll('h1')].some(h => getComputedStyle(h).opacity === '1')",
        timeout=15_000,
    )


def test_public_pages_render_and_hydrate_under_the_csp() -> None:
    with browser_page() as (page, problems):
        for path, name in (("/", "landing"), ("/login", "login"), ("/register", "register")):
            response = page.goto(path, wait_until="networkidle")
            assert response and response.status == 200, path
            csp = response.headers["content-security-policy"]
            assert "'strict-dynamic'" in csp and "nonce-" in csp
            _hydrated(page)
            shot(page, name)
        problems.assert_clean()


def test_register_and_visit_every_page() -> None:
    email = f"ui-{uuid.uuid4().hex[:10]}@example.com"
    with browser_page() as (page, problems):
        # register through the form (only works if React hydrated: otherwise the form does a native GET)
        page.goto("/register")
        _hydrated(page)
        page.fill("#name", "Ui Tester")
        page.fill("#email", email)
        page.fill("#password", PASSWORD)
        page.get_by_role("button", name="Create account").click()
        # new accounts go straight to describing their first app
        page.wait_for_url("**/apps/new", timeout=20_000)
        _hydrated(page)
        shot(page, "new-app")

        page.goto("/dashboard")
        page.get_by_text("The anvil is cold").wait_for(timeout=15_000)
        shot(page, "dashboard-empty")
        page.goto("/settings")
        _hydrated(page)
        page.get_by_text(re.compile("two-factor|authenticator", re.I)).first.wait_for(timeout=15_000)
        shot(page, "settings")

        # unknown runs show a friendly error instead of crashing
        page.goto(f"/runs/{uuid.uuid4()}")
        page.get_by_role("alert").get_by_text("Run not found").wait_for(timeout=15_000)
        problems.assert_clean()


@pytest.mark.skipif(os.environ.get("E2E_NO_LLM") == "1", reason="starts a run, which calls the LLM")
def test_cancel_filter_and_delete_a_run_through_the_ui(user: Browser) -> None:
    ensure_model_key(user)
    with browser_page(user) as (page, problems):
        page.goto("/dashboard")
        _hydrated(page)

        # start a run with the session the browser holds, then watch it on its page
        r = page.request.post(
            "/api/proxy/engine/api/v1/runs",
            data={"prompt": "A one page website for a neighbourhood bicycle repair shop with opening hours"},
        )
        assert r.status == 201, r.text()
        run_id = r.json()["id"]
        page.goto(f"/runs/{run_id}")
        _hydrated(page)
        page.get_by_role("tab", name="Activity").wait_for()
        shot(page, "run-in-progress")

        # cancel needs a second click to confirm
        cancel = page.get_by_role("button", name="Cancel")
        cancel.wait_for(timeout=20_000)
        cancel.click()
        page.get_by_role("button", name="Click again to cancel").click()
        page.get_by_text("Run cancelled").first.wait_for(timeout=20_000)  # toast + timeline entry
        page.get_by_role("heading", name=re.compile("^Cancelled at", re.I)).wait_for(timeout=20_000)
        page.get_by_role("button", name="Resume").wait_for()
        shot(page, "run-cancelled")

        # the dashboard files it under "Stopped" and search narrows the list
        page.goto("/dashboard")
        _hydrated(page)
        page.get_by_role("radio", name=re.compile("^Stopped")).click()
        page.get_by_text("bicycle repair shop").first.wait_for(timeout=10_000)
        page.get_by_placeholder("Search apps").fill("no such app zzz")
        page.get_by_text("No apps match").wait_for()
        shot(page, "dashboard-filtered")
        page.get_by_role("button", name="Show all").click()

        # delete from the run page, also with a confirming second click
        page.goto(f"/runs/{run_id}")
        page.get_by_role("button", name="Delete").click()
        page.get_by_role("button", name="Click again to delete").click()
        page.wait_for_url("**/dashboard", timeout=20_000)
        page.get_by_text("App deleted").wait_for(timeout=10_000)
        problems.assert_clean()


def test_dashboard_on_a_phone(user: Browser) -> None:
    with browser_page(user, viewport={"width": 390, "height": 844}) as (page, problems):
        page.goto("/dashboard")
        _hydrated(page)
        width = page.evaluate("() => document.documentElement.scrollWidth")
        assert width <= 390, f"page scrolls sideways on a phone ({width}px wide)"
        shot(page, "dashboard-phone")
        problems.assert_clean()
