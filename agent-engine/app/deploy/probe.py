"""Checks that deployed apps keep answering, for the agentforge_app_up metric and its alert.

The deployer checks health once, at deploy time. This probe keeps checking every
APP_PROBE_INTERVAL_SECONDS, over the app's public URL, so a crashed container, a full disk or a
reboot that did not bring the app back shows up on the dashboard and as an alert.
"""

from __future__ import annotations

import asyncio
import time
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.metrics import metrics
from app.stacks.base import get_stack
from app.store.db import Database, RunStatus

log = get_logger(__name__)

# Inside the engine container, "localhost" is the container itself, not the machine the apps run on.
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def probe_url(url: str, health_path: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname or ""
    netloc = parts.netloc
    if host in _LOOPBACK:
        netloc = f"host.docker.internal:{parts.port}" if parts.port else "host.docker.internal"
    return urlunsplit((parts.scheme, netloc, health_path or "/", "", ""))


class AppProber:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.interval = settings.app_probe_interval_seconds
        self.db = db
        self._task: asyncio.Task | None = None
        # last check per run id, for the Monitoring page: {"up", "responseSeconds", "checkedAt", "since"}
        self.last: dict[str, dict] = {}

    def start(self) -> None:
        if self.interval > 0:
            self._task = asyncio.create_task(self._loop(), name="app-prober")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            while True:
                try:
                    await self.probe_once(client)
                except Exception:  # noqa: BLE001 - keep probing; a bad row must not stop the loop
                    log.exception("probe.failed")
                await asyncio.sleep(self.interval)

    async def probe_once(self, client: httpx.AsyncClient) -> list[tuple[str, str, bool, float]]:
        runs = await self.db.runs_with_status({RunStatus.DEPLOYED})
        checks = []
        for run in runs:
            url = (run.deployment or {}).get("url")
            if not url:
                continue
            spec = run.spec or {}
            try:
                health = get_stack(spec.get("stack") or run.stack or "static").health_path
            except Exception:  # noqa: BLE001 - unknown stack: the home page is a fair check
                health = "/"
            checks.append((run.id, spec.get("slug") or run.app_name or run.id[:8], url, probe_url(url, health)))

        async def check(run_id: str, app: str, url: str, target: str) -> tuple[str, str, bool, float]:
            started = time.monotonic()
            try:
                up = (await client.get(target)).status_code < 400
            except httpx.HTTPError:
                up = False
            seconds = time.monotonic() - started
            previous = self.last.get(run_id)
            since = previous["since"] if previous and previous["up"] == up else time.time()
            self.last[run_id] = {"up": up, "responseSeconds": round(seconds, 3), "checkedAt": time.time(), "since": since}
            return app, url, up, seconds

        results = await asyncio.gather(*(check(*c) for c in checks))
        for gone in set(self.last) - {c[0] for c in checks}:
            self.last.pop(gone, None)
        m = metrics()
        m.app_up.clear()  # undeployed apps disappear instead of showing as down forever
        m.app_seconds.clear()
        for app, url, up, seconds in results:
            m.app_up.labels(app, url).set(1 if up else 0)
            m.app_seconds.labels(app, url).set(seconds)
        m.apps_deployed.set(len(results))
        down = [app for app, _, up, _ in results if not up]
        if down:
            log.warning("probe.apps_down", apps=down)
        return list(results)
