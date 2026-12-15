"""Real-browser helpers (Playwright, Chromium). Tests using them skip when Playwright is not installed."""

from __future__ import annotations

import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

import pytest

from conftest import BASE_URL, Browser

SHOTS = Path(os.environ.get("E2E_SCREENSHOTS") or Path(tempfile.gettempdir()) / "agentforge-e2e-shots")

# Chromium reports a failed fetch (an expected 404/409 the UI handles) as a console error; those are fine.
BENIGN = re.compile(r"Failed to load resource: the server responded with a status of (401|403|404|409|422)")


class Problems:
    """Everything the browser complained about while a test ran."""

    def __init__(self) -> None:
        self.csp: list[str] = []
        self.errors: list[str] = []

    def attach(self, page) -> None:
        page.on("console", self._console)
        page.on("pageerror", lambda exc: self.errors.append(f"uncaught: {exc}"))

    def _console(self, msg) -> None:
        text = msg.text
        if "/api/v1/preview/" in (msg.location or {}).get("url", ""):
            # the generated site inside the preview frame: its problems are the app's, not the platform's
            print(f"  [preview console] {msg.type}: {text[:200]}")
            return
        if "Content Security Policy" in text or "Refused to" in text:
            self.csp.append(text)
        elif msg.type == "error" and not BENIGN.search(text):
            self.errors.append(text)

    def assert_clean(self) -> None:
        assert not self.csp, "CSP violations:\n" + "\n".join(self.csp)
        assert not self.errors, "browser errors:\n" + "\n".join(self.errors)


def playwright_or_skip():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("pip install playwright && playwright install chromium")
    return sync_playwright


@contextmanager
def browser_page(signed_in: Browser | None = None, viewport: dict | None = None):
    """A Chromium page; with `signed_in`, it shares that client's session cookies."""
    sync_playwright = playwright_or_skip()
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(base_url=BASE_URL, viewport=viewport or {"width": 1440, "height": 900})
        if signed_in is not None:
            host = urlparse(BASE_URL).hostname
            context.add_cookies(
                [
                    {"name": c.name, "value": c.value, "domain": host, "path": "/"}
                    for c in signed_in.http.cookies.jar
                    if c.name in ("af_at", "af_rt")
                ]
            )
        page = context.new_page()
        problems = Problems()
        problems.attach(page)
        try:
            yield page, problems
        finally:
            context.close()
            browser.close()


def shot(page, name: str) -> Path:
    page.wait_for_timeout(1000)  # let entrance and layout animations settle
    path = SHOTS / f"{name}.png"
    page.screenshot(path=str(path), full_page=True)
    return path
