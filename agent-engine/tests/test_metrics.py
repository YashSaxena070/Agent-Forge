"""Prometheus metrics: run stages, LLM calls, the deployed-app probe and the /metrics endpoint."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
from prometheus_client import REGISTRY

from app.core.metrics import metrics
from app.deploy.probe import AppProber, probe_url
from app.llm.client import FakeLLM
from app.main import create_app
from tests.fakes import ScriptedTeam
from tests.test_llm_fallback import OVERLOADED, ProviderError, make_llm, no_retry_wait  # noqa: F401 - fixture
from tests.test_pipeline_e2e import settings, wait_for  # noqa: F401 - fixture re-export


def value(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_status_changes_count_statuses_and_time_stages():
    m = metrics()
    run = str(uuid.uuid4())
    before = {
        "planning": value("agentforge_run_status_total", status="planning"),
        "testing": value("agentforge_run_status_total", status="testing"),
        "stage_planning": value("agentforge_run_stage_seconds_count", stage="planning"),
        "stage_testing": value("agentforge_run_stage_seconds_count", stage="testing"),
        "built": value("agentforge_run_build_seconds_count", outcome="ready"),
        "deployed": value("agentforge_run_status_total", status="deployed"),
    }
    for status in (
        "queued",
        "planning",
        "designing",
        "coding",
        "testing",
        "testing",
        "fixing",
        "testing",
        "awaiting_approval",
        "deploying",
        "deployed",
    ):
        m.status_changed(run, status)

    assert value("agentforge_run_status_total", status="planning") == before["planning"] + 1
    # testing -> testing (write the tests, then run them) is one stay, not two
    assert value("agentforge_run_status_total", status="testing") == before["testing"] + 2
    assert value("agentforge_run_stage_seconds_count", stage="planning") == before["stage_planning"] + 1
    assert value("agentforge_run_stage_seconds_count", stage="testing") == before["stage_testing"] + 2
    assert value("agentforge_run_build_seconds_count", outcome="ready") == before["built"] + 1
    assert value("agentforge_run_status_total", status="deployed") == before["deployed"] + 1
    assert run not in m._entered and run not in m._started  # nothing left behind per run


def test_probe_url_reaches_apps_on_this_machine_from_inside_the_engine_container():
    assert probe_url("http://localhost:8100", "/health") == "http://host.docker.internal:8100/health"
    assert probe_url("http://127.0.0.1:8101/", "/") == "http://host.docker.internal:8101/"
    assert probe_url("http://apps.example.com:8102", "/health") == "http://apps.example.com:8102/health"


async def test_probe_marks_apps_up_or_down_and_forgets_undeployed_ones():
    def deployed(slug: str, stack: str, url: str) -> SimpleNamespace:
        return SimpleNamespace(
            id=str(uuid.uuid4()),
            app_name=slug,
            stack=stack,
            spec={"slug": slug, "stack": stack},
            deployment={"url": url},
        )

    rows = [
        deployed("tea-ok", "node", "http://localhost:8100"),
        deployed("tea-down", "static", "http://localhost:8101"),
    ]

    class FakeDb:
        async def runs_with_status(self, _statuses):
            return rows

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.port == 8100 and request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        raise httpx.ConnectError("refused", request=request)

    prober = AppProber(SimpleNamespace(app_probe_interval_seconds=60), FakeDb())  # type: ignore[arg-type]
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await prober.probe_once(client)
        assert value("agentforge_app_up", app="tea-ok", url="http://localhost:8100") == 1
        assert value("agentforge_app_up", app="tea-down", url="http://localhost:8101") == 0
        assert value("agentforge_apps_deployed") == 2

        rows.pop()  # undeployed
        await prober.probe_once(client)
        assert (
            REGISTRY.get_sample_value("agentforge_app_up", {"app": "tea-down", "url": "http://localhost:8101"}) is None
        )
        assert value("agentforge_apps_deployed") == 1


async def test_llm_calls_are_counted_per_model_and_outcome(tmp_path):
    llm, _ = make_llm(
        tmp_path,
        {"gemini-flash-latest": [ProviderError(503, OVERLOADED)], "gemini-3.6-flash": ["answer"]},
    )
    labels = {"provider": "gemini", "agent": "metrics-test"}
    ok = value("agentforge_llm_calls_total", model="gemini-3.6-flash", outcome="ok", **labels)
    over = value("agentforge_llm_calls_total", model="gemini-flash-latest", outcome="overloaded", **labels)
    retries = value("agentforge_llm_retries_total", model="gemini-flash-latest", reason="overloaded")
    tokens = value("agentforge_llm_tokens_total", provider="gemini", model="gemini-3.6-flash", direction="output")

    assert await llm.complete("sys", "hi", agent="metrics-test") == "answer"

    assert value("agentforge_llm_calls_total", model="gemini-3.6-flash", outcome="ok", **labels) == ok + 1
    assert value("agentforge_llm_calls_total", model="gemini-flash-latest", outcome="overloaded", **labels) == over + 1
    assert value("agentforge_llm_retries_total", model="gemini-flash-latest", reason="overloaded") == retries + 2
    assert value("agentforge_llm_tokens_total", provider="gemini", model="gemini-3.6-flash", direction="output") == (
        tokens + 5
    )


async def test_metrics_endpoint_reports_a_finished_run(settings):  # noqa: F811
    app = create_app(settings, llm=FakeLLM(ScriptedTeam()))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            started = value("agentforge_runs_started_total")
            run_id = (await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()[
                "id"
            ]
            run = await wait_for(client, run_id, {"awaiting_approval", "failed"})
            assert run["status"] == "awaiting_approval", run.get("error")

            text = (await client.get("/metrics")).text
            for name in (
                "agentforge_runs_active",
                "agentforge_run_stage_seconds_bucket",
                "agentforge_run_build_seconds_count",
                "agentforge_test_runs_total",
                "agentforge_fix_rounds_count",
                "agentforge_llm_calls_total",
            ):
                assert name in text, name
            assert value("agentforge_runs_started_total") == started + 1
            assert value("agentforge_test_runs_total", stack="static", result="passed") >= 1


# ── Monitoring page API ─────────────────────────────────────────────────────


def test_run_summary_counts_outcomes_stage_times_and_fix_rounds():
    from datetime import UTC, datetime, timedelta

    from app.api.monitoring import summarize_runs

    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    t0 = now - timedelta(hours=2)

    def run(id, status, **kw):
        return SimpleNamespace(id=id, status=status, created_at=t0, deployment=kw.get("deployment"), usage={})

    def ev(i, run_id, stage, minutes):
        return SimpleNamespace(id=i, run_id=run_id, type="run.status", message=stage, ts=t0 + timedelta(minutes=minutes))

    runs = [run("a", "deployed", deployment={"status": "healthy"}), run("b", "failed"), run("c", "cancelled")]
    events = [
        ev(1, "a", "planning", 0), ev(2, "a", "coding", 1), ev(3, "a", "testing", 6), ev(4, "a", "fixing", 8),
        ev(5, "a", "testing", 10), ev(6, "a", "awaiting_approval", 12), ev(7, "a", "deploying", 40),
        ev(8, "a", "deployed", 41), ev(9, "b", "planning", 0), ev(10, "b", "failed", 3),
    ]
    out = summarize_runs(runs, events, 7, now)
    assert out["counts"] == {"started": 3, "ok": 1, "failed": 1, "stopped": 1, "running": 0, "waiting": 0, "live": 1}
    assert out["successRate"] == 0.5
    assert out["build"] == {"medianSeconds": 720.0, "p90Seconds": 720.0, "runs": 1}  # prompt to approval: 12 min
    assert out["firstTimePassRate"] == 0.0 and out["medianFixRounds"] == 1.0
    stages = {s["stage"]: s for s in out["stages"]}
    assert stages["coding"]["medianSeconds"] == 300.0 and stages["planning"]["samples"] == 2
    assert "awaiting_approval" not in stages  # the wait for a person is not build time
    assert stages["deploying"]["medianSeconds"] == 60.0
    assert [s["stage"] for s in out["stages"]] == ["planning", "coding", "testing", "fixing", "deploying"]
    assert len(out["daily"]) == 7 and out["daily"][-1] == {"date": "2026-12-17", "ok": 1, "failed": 1, "stopped": 1, "running": 0}


def test_histogram_median_interpolates_inside_the_bucket():
    from app.api.monitoring import _histogram_median

    assert _histogram_median([(1.0, 0), (10.0, 10), (float("inf"), 10)]) == 5.5
    assert _histogram_median([]) is None


def test_platform_section_is_for_monitoring_admins_only():
    from app.api.monitoring import is_monitoring_admin
    from app.core.config import Settings
    from app.core.security import Principal

    you = Principal(user_id="u", email="You@Example.com", role="USER", token="t")  # noqa: S106
    other = Principal(user_id="o", email="other@example.com", role="USER", token="t")  # noqa: S106
    assert is_monitoring_admin(Settings(env="test"), other)  # private install: everyone signed in
    locked = Settings(env="test", monitoring_admin_emails="you@example.com, ops@example.com")
    assert is_monitoring_admin(locked, you) and not is_monitoring_admin(locked, other)


async def test_monitoring_endpoint_after_a_run(settings):  # noqa: F811
    app = create_app(settings, llm=FakeLLM(ScriptedTeam()))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            run_id = (await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()["id"]
            await wait_for(client, run_id, {"awaiting_approval", "failed"})

            r = await client.get("/api/v1/monitoring", params={"days": 7})
            assert r.status_code == 200, r.text
            data = r.json()
            assert data["runs"]["counts"]["started"] == 1 and data["runs"]["counts"]["waiting"] == 1
            assert data["runs"]["build"]["runs"] == 1 and {s["stage"] for s in data["runs"]["stages"]} >= {"planning", "coding"}
            assert {a["agent"] for a in data["agents"]} >= {"planner", "developer"}
            plat = data["platform"]
            assert [s["name"] for s in plat["services"]] == ["Engine", "Backend", "Database"]
            assert plat["services"][2]["up"] is True and plat["server"]["cpus"] >= 1
            assert (await client.get("/api/v1/monitoring", params={"days": 0})).status_code == 422
