"""End-to-end: prompt -> plan -> code -> tests (with fix loop) -> security (with fix loop)
-> review -> package -> human approval, using a scripted LLM and the subprocess sandbox."""

from __future__ import annotations

import asyncio
import io
import zipfile

import httpx
import pytest

from app.core.config import Settings
from app.llm.client import FakeLLM
from app.main import create_app
from tests.fakes import FEATURE_TESTS, ScriptedTeam, block


@pytest.fixture
def settings(tmp_path):
    return Settings(
        env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path}/engine.db",
        workspace_dir=tmp_path / "ws",
        auth_disabled=True,
        sandbox_mode="subprocess",
        llm_provider="fake",
        max_fix_iterations=3,
        app_probe_interval_seconds=0,
    )


async def wait_for(client, run_id, statuses, timeout=60):
    deadline = asyncio.get_event_loop().time() + timeout
    while True:
        run = (await client.get(f"/api/v1/runs/{run_id}")).json()
        if run["status"] in statuses and not run["executing"]:
            return run
        if asyncio.get_event_loop().time() > deadline:
            raise AssertionError(f"timed out in status {run['status']}: {run.get('error')}")
        await asyncio.sleep(0.2)


async def test_full_pipeline_reaches_approval_then_finishes(settings):
    team = ScriptedTeam()
    app = create_app(settings, llm=FakeLLM(team))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})
            assert r.status_code == 201, r.text
            run_id = r.json()["id"]

            run = await wait_for(client, run_id, {"awaiting_approval", "failed"})
            assert run["status"] == "awaiting_approval", run.get("error")
            assert run["appName"] == "Leaf & Kettle Tea Cafe"
            assert run["testReport"]["passed"] is True
            assert run["testReport"]["total"] >= 9
            assert not [f for f in run["securityReport"]["findings"] if f["severity"] == "high"]
            assert run["review"]["score"] == 8
            assert team.fix_calls == 2  # one test failure fix + one security fix

            events = (await client.get(f"/api/v1/runs/{run_id}/events")).json()
            types = [e["type"] for e in events]
            assert "tests.completed" in types and "security.completed" in types
            assert types[-1] == "approval.required"

            files = {f["path"] for f in (await client.get(f"/api/v1/runs/{run_id}/files")).json()}
            assert {"site/index.html", "site/menu.html", "Dockerfile", "README.md", "deploy/k8s.yaml"} <= files
            # protected template must not have been overwritten by the model
            docker = (await client.get(f"/api/v1/runs/{run_id}/files/content", params={"path": "Dockerfile"})).json()
            assert "nginx-unprivileged" in docker["content"]
            # path traversal is rejected
            bad = await client.get(f"/api/v1/runs/{run_id}/files/content", params={"path": "../../engine.db"})
            assert bad.status_code in (400, 404)

            # request a revision, which loops back through fix -> test -> security -> review
            r = await client.post(f"/api/v1/runs/{run_id}/decision", json={"action": "revise", "feedback": "Add Sencha to the menu"})
            assert r.status_code == 200, r.text
            run = await wait_for(client, run_id, {"awaiting_approval", "failed"})
            assert run["status"] == "awaiting_approval"

            r = await client.post(f"/api/v1/runs/{run_id}/decision", json={"action": "finish"})
            assert r.status_code == 200
            run = await wait_for(client, run_id, {"completed", "failed"})
            assert run["status"] == "completed"

            z = await client.get(f"/api/v1/runs/{run_id}/download")
            names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
            assert "site/menu.html" in names and "tests/test_features.py" in names


async def test_run_fails_when_fix_budget_is_exhausted(settings):
    settings.max_fix_iterations = 1

    class Stubborn(ScriptedTeam):
        def __call__(self, agent, system, user):
            if agent == "developer" and "Now write these files:" not in user:
                self.fix_calls += 1
                return ""  # never fixes anything
            return super().__call__(agent, system, user)

    app = create_app(settings, llm=FakeLLM(Stubborn()))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            run_id = (await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()["id"]
            run = await wait_for(client, run_id, {"failed", "awaiting_approval"})
            assert run["status"] == "failed"
            assert "fix attempts" in run["error"]
            # retry grants a fresh fix budget
            r = await client.post(f"/api/v1/runs/{run_id}/retry", json={"hint": "remove the broken link"})
            assert r.status_code == 200, r.text
            run = await wait_for(client, run_id, {"failed", "awaiting_approval"})
            assert run["status"] == "failed"


async def test_llm_error_marks_run_failed_and_is_retryable(settings):
    calls = {"n": 0}
    team = ScriptedTeam()

    def flaky(agent, system, user):
        if agent == "architect" and calls["n"] == 0:
            calls["n"] += 1
            raise RuntimeError("429 rate limited")
        return team(agent, system, user)

    app = create_app(settings, llm=FakeLLM(flaky))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            run_id = (await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()["id"]
            run = await wait_for(client, run_id, {"failed", "awaiting_approval"})
            assert run["status"] == "failed" and "429" in run["error"]
            assert (await client.post(f"/api/v1/runs/{run_id}/retry")).status_code == 200
            run = await wait_for(client, run_id, {"failed", "awaiting_approval"})
            assert run["status"] == "awaiting_approval"
            # planner must not have been called twice: retry resumes from the failed step
            assert sum(1 for a, _ in app.state.services.deps.llm.calls if a == "planner") == 1


async def test_decision_validation(settings):
    app = create_app(settings, llm=FakeLLM(ScriptedTeam()))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            run_id = (await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()["id"]
            await wait_for(client, run_id, {"awaiting_approval", "failed"})
            r = await client.post(f"/api/v1/runs/{run_id}/decision", json={"action": "revise"})
            assert r.status_code == 422
            r = await client.post(f"/api/v1/runs/{run_id}/decision", json={"action": "deploy", "targetId": "abc"})
            assert r.status_code == 422  # remote target needs a project
            assert (await client.post("/api/v1/runs", json={"prompt": "short"})).status_code == 422


async def test_qa_reviews_tests_that_keep_failing_after_a_fix(settings):
    # QA's first test file asserts something the spec never asked for; the developer can't "fix" that,
    # so after one fix leaves the same test failing, QA re-checks its tests instead of burning the budget.
    wrong = FEATURE_TESTS + '''
    def test_home_mentions_free_wifi(self):
        self.assertIn("free wifi", (SITE / "index.html").read_text(encoding="utf-8").lower())
'''

    class WrongTests(ScriptedTeam):
        reviews = 0

        def __call__(self, agent, system, user):
            if agent == "qa":
                if "did not change which ones fail" not in user:
                    return block("tests/test_features.py", wrong)
                self.reviews += 1
                assert "test_home_mentions_free_wifi" in user  # the failing test reaches QA...
                assert "def test_menu_lists_masala_chai" not in user  # ...but not the passing ones
                assert "PAGE OUTLINE" in user and "load('/menu')" in user
                return "Wifi was never asked for.\n```python\n# REMOVE test_home_mentions_free_wifi\n```"
            return super().__call__(agent, system, user)

    team = WrongTests()
    app = create_app(settings, llm=FakeLLM(team))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            run_id = (await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()["id"]
            run = await wait_for(client, run_id, {"failed", "awaiting_approval"})
            assert run["status"] == "awaiting_approval", run.get("error")
            assert team.reviews == 1
            events = (await client.get(f"/api/v1/runs/{run_id}/events")).json()
            assert any(e["message"] == "Revised the feature tests: removed test_home_mentions_free_wifi" for e in events)
            params = {"path": "tests/test_features.py"}
            tests = (await client.get(f"/api/v1/runs/{run_id}/files/content", params=params)).json()["content"]
            assert "free_wifi" not in tests and "test_menu_lists_masala_chai" in tests
            # menu fix, one fruitless fix, then the security fix: the review itself used no attempt
            assert team.fix_calls == 3
