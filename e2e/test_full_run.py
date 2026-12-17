"""The whole product, end to end, with the real LLM configured in .env.

prompt -> plan -> design -> code -> QA tests (sandbox) -> fix loop -> security -> review -> package
-> approval -> deploy to local Docker -> app answers on its port -> stop -> delete.

Opt-in because it spends LLM quota and takes several minutes:  E2E_REAL_RUN=1 pytest e2e -k full_run -s
"""

from __future__ import annotations

import io
import json
import os
import re
import time
import zipfile

import httpx
import pytest

from conftest import Browser, ensure_model_key

pytestmark = pytest.mark.skipif(os.environ.get("E2E_REAL_RUN") != "1", reason="set E2E_REAL_RUN=1 to spend LLM quota")

PROMPT = os.environ.get("E2E_PROMPT") or (
    "A website for 'Leaf & Kettle', a cosy tea cafe in Bangalore. Pages: home with a welcoming hero, "
    "a menu with 6 teas and 3 snacks with prices in rupees, an about page with our story, and a contact page "
    "with the address, opening hours (8am to 9pm daily) and phone number. Warm, earthy colours."
)
TIMEOUT = int(os.environ.get("E2E_RUN_TIMEOUT", "1800"))


def wait_for(user: Browser, run_id: str, statuses: set[str], timeout: int = TIMEOUT) -> dict:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        run = user.data(user.engine("GET", f"/api/v1/runs/{run_id}"))
        if run["status"] != last:
            print(f"  [{time.strftime('%H:%M:%S')}] {run['status']}", flush=True)
            last = run["status"]
        if run["status"] in statuses and not run.get("executing"):
            return run
        if run["status"] == "failed" and "failed" not in statuses:
            events = user.data(user.engine("GET", f"/api/v1/runs/{run_id}/events"))
            tail = "\n".join(f"{e['agent']}: {e['message'][:300]}" for e in events[-12:])
            pytest.fail(f"run failed: {run['error']}\n{tail}")
        time.sleep(5)
    pytest.fail(f"run did not reach {statuses} within {timeout}s (last status {last})")


def read_sse(user: Browser, run_id: str, limit: int = 5) -> list[dict]:
    events: list[dict] = []
    with user.http.stream("GET", f"/api/proxy/engine/api/v1/runs/{run_id}/stream", headers={"accept": "text/event-stream"}) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        kind = ""
        for line in r.iter_lines():
            if line.startswith("event:"):
                kind = line[6:].strip()
            elif line.startswith("data:") and kind == "run-event":
                events.append(json.loads(line[5:]))
                if len(events) >= limit:
                    break
    return events


def _preview_in_browser(user: Browser, rid: str, app_name: str) -> None:
    """The Preview tab shows the generated site in its sandboxed frame (when Playwright is installed)."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("  (playwright not installed: browser preview check skipped)")
        return
    from ui import browser_page, shot

    with browser_page(user) as (page, problems):
        page.goto(f"/runs/{rid}")
        page.get_by_role("tab", name="Preview").click()
        frame_el = page.locator('iframe[title="Preview of the generated app"]')
        frame_el.wait_for(timeout=20_000)
        assert frame_el.get_attribute("sandbox") == "allow-scripts allow-forms allow-popups allow-modals"
        frame = frame_el.content_frame
        frame.locator("body").wait_for(timeout=20_000)
        words = [w for w in re.findall(r"[A-Za-z]{4,}", app_name)][:1]
        if words:
            frame.get_by_text(re.compile(words[0], re.I)).first.wait_for(timeout=20_000)
        # the generated page cannot reach the parent (opaque origin)
        assert page.evaluate("() => { try { return !!document.querySelector('iframe').contentWindow.document; } catch { return false; } }") is False
        shot(page, "preview-desktop")
        page.get_by_role("radio", name=re.compile("Phone")).click()
        shot(page, "preview-phone")
        problems.assert_clean()


def test_full_run_build_review_deploy_and_stop(user: Browser, org: dict, project: dict) -> None:
    ensure_model_key(user)
    run = user.data(
        user.engine("POST", "/api/v1/runs", json={"prompt": PROMPT, "organizationId": org["id"], "projectId": project["id"]}),
        201,
    )
    rid = run["id"]
    assert run["status"] == "queued"

    # live event stream (replays history first)
    streamed = read_sse(user, rid, limit=3)
    assert streamed[0]["type"] == "run.created"
    assert [e["id"] for e in streamed] == sorted(e["id"] for e in streamed)

    run = wait_for(user, rid, {"awaiting_approval"})
    spec, tests, security, review = run["spec"], run["testReport"], run["securityReport"], run["review"]
    assert spec["stack"] in ("static", "node", "fastapi") and len(spec["pages"]) >= 3
    assert tests["passed"] is True and tests["total"] >= 5, tests["output"][-2000:]
    assert not [f for f in security["findings"] if f["severity"] == "high"]
    assert 0 <= review["score"] <= 10
    assert sum(u["calls"] for u in run["usage"].values()) >= 5

    files = {f["path"] for f in user.data(user.engine("GET", f"/api/v1/runs/{rid}/files"))}
    for required in ("Dockerfile", "README.md", "docker-compose.yml", "deploy/k8s.yaml", "tests/htmlutil.py", "tests/test_features.py"):
        assert required in files, f"{required} missing from {sorted(files)}"

    readme = user.data(user.engine("GET", f"/api/v1/runs/{rid}/files/content", params={"path": "README.md"}))
    assert spec["app_name"] in readme["content"]
    for bad in ("../../etc/passwd", "/etc/passwd", "..\\..\\secrets"):
        assert user.engine("GET", f"/api/v1/runs/{rid}/files/content", params={"path": bad}).status_code in (400, 404)

    zipped = user.engine("GET", f"/api/v1/runs/{rid}/download")
    assert zipped.status_code == 200 and zipped.headers["content-type"] == "application/zip"
    assert "Dockerfile" in zipfile.ZipFile(io.BytesIO(zipped.content)).namelist()

    if spec["stack"] == "static":
        preview = user.data(user.engine("POST", f"/api/v1/runs/{rid}/preview"))
        # no cookies: a sandboxed frame does not send them, the signed path is enough
        anon = httpx.Client(base_url=str(user.http.base_url), timeout=30)
        page = anon.get(f"/api/proxy/engine{preview['path']}")
        assert page.status_code == 200 and "text/html" in page.headers["content-type"]
        csp = page.headers["content-security-policy"]
        assert csp.startswith("sandbox") and "allow-same-origin" not in csp
        assert page.headers["x-frame-options"] == "SAMEORIGIN" and page.headers["referrer-policy"] == "no-referrer"
        assert not re.search(r'(?:href|src)="/(?!/)', page.text)  # root-relative links stay inside the preview
        for p in spec["pages"][1:3]:
            sub = anon.get(f"/api/proxy/engine{preview['path']}{p['path'].strip('/')}")
            assert sub.status_code == 200, (p, sub.status_code)
        anon.close()
        _preview_in_browser(user, rid, spec["app_name"])

    # nobody else can touch it
    assert user.engine("POST", f"/api/v1/runs/{rid}/retry").status_code == 409

    # approve and deploy to this machine
    user.data(user.engine("POST", f"/api/v1/runs/{rid}/decision", json={"action": "deploy", "targetId": "local"}))
    run = wait_for(user, rid, {"deployed", "awaiting_approval"}, timeout=600)
    assert run["status"] == "deployed", run.get("error") or run
    url = run["deployment"]["url"]
    # a live app cannot be deleted (that would orphan its container)
    assert user.engine("DELETE", f"/api/v1/runs/{rid}").status_code == 409
    page = httpx.get(url, timeout=20)
    assert page.status_code == 200 and "<html" in page.text.lower()
    assert page.headers.get("x-frame-options") == "DENY"
    assert "content-security-policy" in page.headers
    if spec["stack"] == "node":
        assert httpx.get(url.rstrip("/") + "/health", timeout=10).json() == {"status": "ok"}
        missing = httpx.get(url.rstrip("/") + "/api/does-not-exist", timeout=10)
        assert missing.status_code == 404 and missing.headers["content-type"].startswith("application/json")

    # stop it
    stopped = user.data(user.engine("POST", f"/api/v1/runs/{rid}/undeploy"))
    assert stopped["removed"] >= 1
    with pytest.raises(httpx.HTTPError):
        httpx.get(url, timeout=5)

    # and clean up
    assert user.engine("DELETE", f"/api/v1/runs/{rid}").status_code == 204
    assert user.engine("GET", f"/api/v1/runs/{rid}").status_code == 404
