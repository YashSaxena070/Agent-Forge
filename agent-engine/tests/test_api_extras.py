"""Cancel / resume, live preview, fix-gate reporting and failure mapping toward the backend and Docker."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from app.api import preview
from app.core.backend_client import BackendClient, BackendUnavailable
from app.core.config import Settings
from app.core.security import Principal
from app.deploy.docker_deployer import DeployError, DeployTarget, DockerDeployer
from app.llm.client import FakeLLM
from app.main import create_app
from tests.fakes import ScriptedTeam
from tests.test_pipeline_e2e import settings, wait_for  # noqa: F401 - fixture re-export

# ── preview helpers ─────────────────────────────────────────────────────────


def test_preview_token_round_trip_tamper_and_expiry():
    key = b"k" * 32
    token, expires = preview.sign(key, "run-1", 60, now=1000)
    assert expires == 1060
    assert preview.verify(key, token, now=1059) == "run-1"
    assert preview.verify(key, token, now=1061) is None  # expired
    assert preview.verify(b"x" * 32, token, now=1000) is None  # other key
    run_id, exp, sig = token.rsplit(".", 2)
    assert preview.verify(key, f"run-2.{exp}.{sig}", now=1000) is None  # other run
    assert preview.verify(key, f"{run_id}.{int(exp) + 999}.{sig}", now=1000) is None  # extended expiry
    assert preview.verify(key, "garbage", now=1000) is None


def test_preview_rewrites_root_relative_urls_by_depth():
    html = '<link href="/css/a.css"><a href="/">Home</a><a href="//cdn.x/y">cdn</a><img src=\'/i.svg\'><a href="#top">'
    top = preview.rewrite_root_relative(html, "menu", "text/html")
    assert 'href="./css/a.css"' in top and 'href="./"' in top and "src='./i.svg'" in top
    assert 'href="//cdn.x/y"' in top and 'href="#top"' in top
    nested = preview.rewrite_root_relative(html, "blog/post", "text/html")
    assert 'href="../css/a.css"' in nested
    css = preview.rewrite_root_relative("body{background:url(/images/bg.svg)} a{b:url('//x/y')}", "css/styles.css", "text/css")
    assert "url(../images/bg.svg)" in css and "url('//x/y')" in css


def test_preview_resolves_files_like_nginx_and_blocks_escapes(tmp_path):
    site = tmp_path / "site"
    (site / "css").mkdir(parents=True)
    (site / "index.html").write_text("home")
    (site / "menu.html").write_text("menu")
    (site / "css" / "styles.css").write_text("css")
    (tmp_path / "secret.txt").write_text("nope")
    (site / ".env").write_text("nope")
    assert preview.resolve_file(site, "") == (site / "index.html").resolve()
    assert preview.resolve_file(site, "menu") == (site / "menu.html").resolve()
    assert preview.resolve_file(site, "menu.html") == (site / "menu.html").resolve()
    assert preview.resolve_file(site, "css/styles.css") == (site / "css" / "styles.css").resolve()
    for bad in ("../secret.txt", "css/../../secret.txt", ".env", "/etc/passwd", "..\\secret.txt", "missing"):
        assert preview.resolve_file(site, bad) is None, bad


# ── API: preview, fix gates, cancel / resume ────────────────────────────────


async def test_preview_serves_the_generated_site_sandboxed(settings):  # noqa: F811
    app = create_app(settings, llm=FakeLLM(ScriptedTeam()))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            run_id = (await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()["id"]
            await wait_for(client, run_id, {"awaiting_approval", "failed"})

            r = await client.post(f"/api/v1/runs/{run_id}/preview")
            assert r.status_code == 200, r.text
            path = r.json()["path"]
            assert path.startswith("/api/v1/preview/") and path.endswith("/") and r.json()["expiresAt"]

            home = await client.get(path)
            assert home.status_code == 200 and home.headers["content-type"].startswith("text/html")
            assert home.headers["content-security-policy"].startswith("sandbox allow-scripts")
            assert "allow-same-origin" not in home.headers["content-security-policy"]
            assert home.headers["referrer-policy"] == "no-referrer"
            assert 'href="./css/styles.css"' in home.text and 'href="./menu"' in home.text

            menu = await client.get(path + "menu")
            assert menu.status_code == 200 and "Masala" in menu.text
            css = await client.get(path + "css/styles.css")
            assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")

            missing = await client.get(path + "no-such-page")
            assert missing.status_code == 404
            assert missing.headers["content-security-policy"].startswith("sandbox")

            # the bare token redirects to the folder form, relative so any proxy prefix survives
            bare = await client.get(path.rstrip("/"))
            assert bare.status_code == 308 and not bare.headers["location"].startswith("/")

            # path traversal and forged tokens get nothing
            assert (await client.get(path + "..%2F..%2Fengine.db")).status_code == 404
            token = path.split("/")[4]
            forged = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
            assert (await client.get(f"/api/v1/preview/{forged}/")).status_code == 404

            # the run-level events say which gate sent the run back each time
            events = (await client.get(f"/api/v1/runs/{run_id}/events")).json()
            fixing = [e["data"] for e in events if e["type"] == "run.status" and e["data"]["status"] == "fixing"]
            assert [f["gate"] for f in fixing] == ["test", "security"]
            assert fixing[0]["attempt"] == 1 and fixing[0]["maxAttempts"] == settings.max_fix_iterations

            # a run whose app is still running cannot be deleted (it would orphan the container)
            db = app.state.services.db
            await db.update_run(run_id, deployment={"status": "running", "container": "af-x-1"})
            assert (await client.delete(f"/api/v1/runs/{run_id}")).status_code == 409
            await db.update_run(run_id, deployment={"status": "stopped", "container": "af-x-1"})

            # after deletion the link is dead
            assert (await client.delete(f"/api/v1/runs/{run_id}")).status_code == 204
            assert (await client.get(path)).status_code == 404


async def test_cancel_stops_a_run_and_retry_resumes_it(settings):  # noqa: F811
    team = ScriptedTeam()
    gate = asyncio.Event()

    async def slow_architect(agent, system, user):
        if agent == "architect" and not gate.is_set():
            await asyncio.sleep(3600)  # hangs until cancelled
        return team(agent, system, user)

    app = create_app(settings, llm=FakeLLM(slow_architect))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            run_id = (await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()["id"]
            for _ in range(100):
                if (await client.get(f"/api/v1/runs/{run_id}")).json()["status"] == "designing":
                    break
                await asyncio.sleep(0.05)

            r = await client.post(f"/api/v1/runs/{run_id}/cancel")
            assert r.status_code == 200, r.text
            run = (await client.get(f"/api/v1/runs/{run_id}")).json()
            assert run["status"] == "cancelled" and not run["executing"]
            assert (await client.post(f"/api/v1/runs/{run_id}/cancel")).status_code == 409

            gate.set()
            assert (await client.post(f"/api/v1/runs/{run_id}/retry")).status_code == 200
            run = await wait_for(client, run_id, {"awaiting_approval", "failed"})
            assert run["status"] == "awaiting_approval", run.get("error")
            # planning finished before the cancel, so it is not repeated
            assert sum(1 for a, _ in app.state.services.deps.llm.calls if a == "planner") == 1
            types = [e["type"] for e in (await client.get(f"/api/v1/runs/{run_id}/events")).json()]
            assert "run.cancelled" in types and "run.retry" in types


async def test_create_run_validates_ids_and_preview_needs_a_site(settings):  # noqa: F811
    app = create_app(settings, llm=FakeLLM(ScriptedTeam()))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            bad = await client.post(
                "/api/v1/runs",
                json={"prompt": "Build a website for my tea cafe", "organizationId": "x", "projectId": "y"},
            )
            assert bad.status_code == 422
            assert (await client.post("/api/v1/runs/nope/preview")).status_code == 404
            assert (await client.post("/api/v1/runs/nope/cancel")).status_code == 404


# ── failures toward the backend and Docker ──────────────────────────────────


def _client_with(handler) -> BackendClient:
    client = BackendClient(Settings(env="test", auth_disabled=False, internal_api_token="t" * 32))
    client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://backend")
    return client


PRINCIPAL = Principal(user_id="u1", email="a@b.co", role="USER", token="tok")  # noqa: S106


@pytest.mark.parametrize(
    ("handler", "error"),
    [
        (lambda req: httpx.Response(500, json={"message": "boom"}), BackendUnavailable),
        (lambda req: httpx.Response(503, text="down"), BackendUnavailable),
        (lambda req: (_ for _ in ()).throw(httpx.ConnectError("refused")), BackendUnavailable),
        (lambda req: httpx.Response(403, json={}), PermissionError),
        (lambda req: httpx.Response(400, json={}), PermissionError),
        (lambda req: httpx.Response(404, json={}), PermissionError),
    ],
)
async def test_backend_failures_map_to_clear_errors(handler, error):
    client = _client_with(handler)
    with pytest.raises(error):
        await client.check_project_access(PRINCIPAL, "org", "proj")
    await client.aclose()


async def test_backend_project_access_ok_and_target_lookup_errors():
    def handler(req: httpx.Request) -> httpx.Response:
        if "/internal/" in req.url.path:
            return httpx.Response(404, json={})
        assert req.headers["authorization"] == "Bearer tok"
        return httpx.Response(200, json={"data": {"id": "proj"}})

    client = _client_with(handler)
    assert (await client.check_project_access(PRINCIPAL, "org", "proj"))["id"] == "proj"
    with pytest.raises(LookupError):
        await client.resolve_deploy_target("t1", "org", "u1")
    await client.aclose()


def test_unreachable_remote_docker_is_a_deploy_error():
    deployer = DockerDeployer(Settings(env="test"))
    target = DeployTarget(
        type="REMOTE_DOCKER_TLS",
        docker_host="tcp://127.0.0.1:1",
        tls_ca_cert="not a cert",
        tls_client_cert="not a cert",
        tls_client_key="not a key",
    )
    with pytest.raises(DeployError):
        deployer.check(target)
    with pytest.raises(DeployError):
        deployer.check(DeployTarget(type="REMOTE_DOCKER_TLS", docker_host="http://insecure"))
