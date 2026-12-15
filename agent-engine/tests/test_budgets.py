"""Requests must fit small free-tier limits (e.g. Groq: 8K tokens per minute, prompt + reserved answer)."""

import asyncio
import time

import httpx

from app.core.config import Settings
from app.llm.client import ChatLLM, FakeLLM, LLMError, TokenRateLimiter, estimate_tokens
from app.main import create_app
from app.pipeline.workspace import Workspace
from tests.fakes import ScriptedTeam
from tests.test_pipeline_e2e import wait_for


def groq_settings(tmp_path, **kw) -> Settings:
    return Settings(
        env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path}/engine.db",
        workspace_dir=tmp_path / "ws",
        auth_disabled=True,
        sandbox_mode="subprocess",
        llm_provider="groq",
        llm_api_key="test",
        **kw,
    )


def test_groq_defaults_fit_the_free_tier(tmp_path):
    s = groq_settings(tmp_path)
    assert s.request_token_budget() == 7000
    assert s.tokens_per_minute() == 7500
    assert s.output_tokens(6000) == 3500
    assert s.small_context


async def test_every_request_fits_the_budget_through_a_whole_run(tmp_path):
    s = groq_settings(tmp_path)
    team = ScriptedTeam()
    seen: list[int] = []

    class BudgetedFake(FakeLLM):
        async def complete(self, system, user, *, agent, max_tokens=None):
            total = estimate_tokens(system, user) + (max_tokens or s.llm_max_output_tokens)
            seen.append(total)
            assert total <= s.request_token_budget(), f"{agent} asked for {total} tokens"
            return await super().complete(system, user, agent=agent, max_tokens=max_tokens)

    app = create_app(s, llm=BudgetedFake(team))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            run_id = (await c.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})).json()["id"]
            run = await wait_for(c, run_id, {"awaiting_approval", "failed"})
            assert run["status"] == "awaiting_approval", run.get("error")
    assert seen and max(seen) <= 7000


def test_snapshot_truncates_and_lists_what_did_not_fit(tmp_path):
    ws = Workspace(tmp_path / "w")
    ws.write("a.html", "x" * 5000)
    ws.write("b.html", "y" * 5000)
    snap = ws.snapshot(["a.html", "b.html"], max_chars=3000)
    assert "truncated" in snap and "not shown to save space: b.html" in snap
    assert len(snap) < 3200


async def test_token_limiter_waits_when_the_minute_is_full():
    lim = TokenRateLimiter(1000)
    await lim.acquire(800)
    lim._booked[0] = (time.monotonic() - 59.0, 800)  # booked almost a minute ago
    started = time.monotonic()
    await lim.acquire(500)
    assert time.monotonic() - started >= 0.9


async def test_oversized_prompt_fails_with_clear_message(tmp_path):
    llm = ChatLLM(groq_settings(tmp_path))
    try:
        await llm.complete("s", "x" * 40_000, agent="developer")
    except LLMError as exc:
        assert "request limit" in str(exc)
    else:
        raise AssertionError("expected LLMError")


async def test_request_too_large_from_provider_is_not_retried(tmp_path):
    llm = ChatLLM(groq_settings(tmp_path, llm_max_retries=5))
    calls = {"n": 0}

    class TooLarge(Exception):
        status_code = 413

    class Model:
        def bind(self, **kw):
            return self

        async def ainvoke(self, messages):
            calls["n"] += 1
            raise TooLarge("Request too large for model")

    llm._models = {name: Model() for name in llm._chain}
    try:
        await asyncio.wait_for(llm.complete("s", "hello", agent="qa"), 5)
    except LLMError as exc:
        assert "LLM_MAX_REQUEST_TOKENS" in str(exc)
    assert calls["n"] == 1


async def test_qa_review_fits_the_budget_with_a_large_site_and_many_failures(tmp_path):
    from app.agents.base import AgentContext
    from app.agents.tester import review_tests
    from app.pipeline.models import ProductSpec
    from app.stacks.base import get_stack
    from tests.fakes import SPEC

    s = groq_settings(tmp_path)
    ws = Workspace(tmp_path / "w")
    section = "<section class='s{0}'><h2>Part {0}</h2><p>{1}</p><ul>{2}</ul></section>"
    for n in range(8):
        body = "".join(section.format(i, "words " * 80, "<li>item</li>" * 12) for i in range(10))
        ws.write(f"site/page{n}.html", f"<html><head><title>P{n}</title></head><body><main>{body}</main></body></html>")
    ws.write("site/index.html", "<html><body><nav><a href='/page1'>One</a></nav></body></html>")
    tests = "import unittest\nfrom htmlutil import load\n\n\nclass T(unittest.TestCase):\n" + "".join(
        f"    def test_{i}(self):\n" + "        self.assertTrue(load('/').has_text('x' * 40))\n" * 8 + "\n"
        for i in range(30)
    )
    ws.write("tests/test_features.py", tests)
    report = "".join(f"FAIL: test_{i} (test_features.T.test_{i})\n" + "Traceback ...\n" * 20 for i in range(30))
    sizes: list[int] = []

    class Recorder(FakeLLM):
        async def complete(self, system, user, *, agent, max_tokens=None):
            sizes.append(estimate_tokens(system, user) + (max_tokens or 0))
            assert "PAGE OUTLINE" in user and "Failure output" in user and "test_3" in user
            return "```python\n# REMOVE test_3\n```"

    async def emit(*_):
        return None

    ctx = AgentContext("r", s, Recorder(lambda *a: ""), emit, ws)
    assert await review_tests(ctx, ProductSpec(**SPEC), get_stack("static"), report)
    assert sizes and max(sizes) <= s.request_token_budget(), sizes
    assert "def test_3(" not in ws.read("tests/test_features.py") and "def test_4(" in ws.read("tests/test_features.py")


def test_nvidia_provider_defaults_and_overrides(tmp_path):
    from app.llm.client import PRESETS, model_chain

    s = Settings(env="test", auth_disabled=True, llm_provider="NVIDIA ", llm_api_key="nvapi-test")
    assert s.llm_provider == "nvidia"  # case and spaces from .env don't matter
    assert model_chain(s) == ["nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3.5-super-vl-120b-a12b"]
    assert PRESETS["nvidia"].base_url == "https://integrate.api.nvidia.com/v1"
    assert (s.llm_requests_per_minute, s.llm_max_output_tokens, s.llm_timeout_seconds) == (30, 16000, 300)
    assert s.request_token_budget() == 64000 and not s.small_context and s.tokens_per_minute() is None
    assert s.output_tokens(6000) == 12000  # room for the model's reasoning on top of the answer
    explicit = Settings(env="test", auth_disabled=True, llm_provider="nvidia", llm_requests_per_minute=5)
    assert explicit.llm_requests_per_minute == 5
    assert groq_settings(tmp_path).llm_requests_per_minute == 8  # other providers keep their defaults
