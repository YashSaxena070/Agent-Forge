"""Provider errors: classification, fallback to other models, and the key-check command."""

import json

import httpx
import pytest
from tenacity import wait_none

from app.core.config import Settings
from app.llm import client as llm_client
from app.llm.check import Checker
from app.llm.client import ChatLLM, LLMError, classify, model_chain


def gemini_settings(tmp_path, **kw) -> Settings:
    return Settings(
        env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path}/engine.db",
        workspace_dir=tmp_path / "ws",
        auth_disabled=True,
        llm_provider="gemini",
        llm_api_key="AIzaTESTKEY000000000000000000000000000",
        llm_requests_per_minute=100000,
        **kw,
    )


OVERLOADED = json.dumps(
    {"error": {"code": 503, "message": "The model is overloaded. Please try again later.", "status": "UNAVAILABLE"}}
)
BAD_KEY = json.dumps(
    {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT",
               "details": [{"reason": "API_KEY_INVALID"}]}}
)
DAILY = (
    "Error code: 429 - You exceeded your current quota. Quota exceeded for metric: "
    "generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 250 "
    "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier"
)


@pytest.mark.parametrize(
    ("status", "message", "kind"),
    [
        (503, OVERLOADED, "overloaded"),
        (500, "internal", "overloaded"),
        (400, BAD_KEY, "auth"),
        (401, "Invalid API Key", "auth"),
        (429, DAILY, "daily_quota"),
        (429, "Rate limit reached on tokens per day (TPD): Limit 200000", "daily_quota"),
        (429, "quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier, limit: 10", "rate_limited"),
        (429, "Quota exceeded for metric: generate_content_free_tier_requests, limit: 0, model: x", "model_unavailable"),
        (404, "models/gemini-9 is not found for API version v1beta", "model_unavailable"),
        (413, "Request too large for model", "too_large"),
        (400, "Invalid argument: temperature", "other"),
    ],
)
def test_classify(status, message, kind):
    assert classify(status, message) == kind


def test_model_chain(tmp_path):
    assert model_chain(gemini_settings(tmp_path)) == ["gemini-flash-latest", "gemini-3.6-flash", "gemini-3.5-flash-lite"]
    assert model_chain(gemini_settings(tmp_path, llm_fallback_models="none")) == ["gemini-flash-latest"]
    assert model_chain(
        gemini_settings(tmp_path, llm_model="gemini-3.6-flash", llm_fallback_models="gemini-3.6-flash, my-model")
    ) == ["gemini-3.6-flash", "my-model"]


# ── ChatLLM fallback ─────────────────────────────────────────────────────────


class ProviderError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"Error code: {status} - {message}")
        self.status_code = status


class Reply:
    def __init__(self, text: str) -> None:
        self.content = text
        self.usage_metadata = {"input_tokens": 10, "output_tokens": 5}


class FakeModel:
    def __init__(self, name: str, script: dict[str, list]) -> None:
        self.name, self.script = name, script
        self.calls = 0

    def bind(self, **_kw):
        return self

    async def ainvoke(self, _messages):
        self.calls += 1
        steps = self.script[self.name]
        step = steps[min(self.calls, len(steps)) - 1]
        if isinstance(step, Exception):
            raise step
        return Reply(step)


def make_llm(tmp_path, script: dict[str, list], **kw) -> tuple[ChatLLM, dict[str, FakeModel]]:
    models: dict[str, FakeModel] = {}

    class TestLLM(ChatLLM):
        def _build(self, name: str) -> object:
            models[name] = FakeModel(name, script)
            return models[name]

    return TestLLM(gemini_settings(tmp_path, **kw)), models


@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    monkeypatch.setattr(llm_client, "RETRY_WAIT", wait_none())


async def test_overloaded_model_falls_back_and_stays_skipped(tmp_path):
    llm, models = make_llm(
        tmp_path,
        {
            "gemini-flash-latest": [ProviderError(503, OVERLOADED)],
            "gemini-3.6-flash": ["first answer", "second answer"],
            "gemini-3.5-flash-lite": ["unused"],
        },
    )
    assert await llm.complete("sys", "hi", agent="planner") == "first answer"
    assert models["gemini-flash-latest"].calls == 3  # retried, then moved on
    # The overloaded model cools down, so the next call goes straight to the fallback.
    assert await llm.complete("sys", "hi", agent="developer") == "second answer"
    assert models["gemini-flash-latest"].calls == 3
    assert "gemini-3.5-flash-lite" not in models


async def test_daily_quota_moves_on_without_retrying(tmp_path):
    llm, models = make_llm(
        tmp_path,
        {"gemini-flash-latest": [ProviderError(429, DAILY)], "gemini-3.6-flash": ["ok"]},
    )
    assert await llm.complete("sys", "hi", agent="planner") == "ok"
    assert models["gemini-flash-latest"].calls == 1


async def test_all_models_overloaded_gives_a_clear_message(tmp_path):
    overloaded = [ProviderError(503, OVERLOADED)]
    llm, models = make_llm(
        tmp_path,
        {"gemini-flash-latest": overloaded, "gemini-3.6-flash": overloaded, "gemini-3.5-flash-lite": overloaded},
        llm_max_retries=2,
    )
    with pytest.raises(LLMError) as err:
        await llm.complete("sys", "hi", agent="planner")
    message = str(err.value)
    assert "overloaded" in message and "your API key works" in message
    assert "python -m app.llm.check" in message
    assert all(m.calls == 2 for m in models.values())


class APITimeoutError(Exception):
    """Named like the OpenAI SDK's timeout error."""


async def test_a_hung_model_fails_over_at_once_and_the_last_retries_once(tmp_path):
    llm, models = make_llm(
        tmp_path,
        {"gemini-flash-latest": [APITimeoutError("Request timed out.")], "gemini-3.6-flash": ["fast answer"]},
    )
    assert await llm.complete("sys", "hi", agent="developer") == "fast answer"
    assert models["gemini-flash-latest"].calls == 1  # no second 300 s wait on the hung model

    hung = [APITimeoutError("Request timed out.")]
    llm, models = make_llm(
        tmp_path,
        {"gemini-flash-latest": hung, "gemini-3.6-flash": hung, "gemini-3.5-flash-lite": hung},
        llm_max_retries=5,
    )
    with pytest.raises(LLMError, match="did not answer in time"):
        await llm.complete("sys", "hi", agent="developer")
    assert [m.calls for m in models.values()] == [1, 1, 2]


async def test_bad_key_fails_fast_without_fallback(tmp_path):
    llm, models = make_llm(
        tmp_path,
        {"gemini-flash-latest": [ProviderError(400, BAD_KEY)], "gemini-3.6-flash": ["unused"]},
    )
    with pytest.raises(LLMError, match="rejected the API key"):
        await llm.complete("sys", "hi", agent="planner")
    assert models["gemini-flash-latest"].calls == 1
    assert "gemini-3.6-flash" not in models


# ── `python -m app.llm.check` ───────────────────────────────────────────────


def run_check(tmp_path, handler) -> tuple[int, str]:
    lines: list[str] = []
    checker = Checker(gemini_settings(tmp_path), transport=httpx.MockTransport(handler), out=lines.append)
    return checker.run(), "\n".join(lines)


def test_check_reports_overloaded_main_model_and_working_fallback(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"].startswith("Bearer AIza")
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "models/gemini-3.6-flash"}]})
        model = json.loads(request.content)["model"]
        if model == "gemini-flash-latest":
            return httpx.Response(503, content=OVERLOADED)
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    code, out = run_check(tmp_path, handler)
    assert code == 0
    assert "API key accepted" in out
    assert "gemini-flash-latest: HTTP 503" in out and "not your key" in out
    assert "Runs will use gemini-3.6-flash automatically" in out
    assert "AIzaTESTKEY" not in out  # the key is masked


def test_check_reports_a_rejected_key(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, content=BAD_KEY)

    code, out = run_check(tmp_path, handler)
    assert code == 1
    assert "API key rejected (HTTP 400)" in out and "aistudio.google.com/apikey" in out


async def test_empty_answer_from_a_reasoning_model_retries_with_low_effort_then_falls_back(tmp_path):
    chain = "openai/gpt-oss-120b, openai/gpt-oss-20b"
    llm, models = make_llm(
        tmp_path,
        {"openai/gpt-oss-120b": ["", "answer after less thinking"], "openai/gpt-oss-20b": ["unused"]},
        llm_model="openai/gpt-oss-120b",
        llm_fallback_models=chain,
    )
    binds: list[dict] = []
    original = FakeModel.bind

    def recording_bind(self, **kw):
        binds.append(kw)
        return original(self, **kw)

    FakeModel.bind = recording_bind
    try:
        assert await llm.complete("sys", "hi", agent="qa") == "answer after less thinking"
        assert binds[-1].get("reasoning_effort") == "low" and "reasoning_effort" not in binds[0]
        assert "openai/gpt-oss-20b" not in models

        # still empty with less thinking: move on to the next model instead of failing the run
        llm, models = make_llm(
            tmp_path,
            {"openai/gpt-oss-120b": ["", ""], "openai/gpt-oss-20b": ["fallback answer"]},
            llm_model="openai/gpt-oss-120b",
            llm_fallback_models=chain,
        )
        assert await llm.complete("sys", "hi", agent="qa") == "fallback answer"

        # every model empty: one clear error
        llm, _ = make_llm(
            tmp_path,
            {"openai/gpt-oss-120b": [""], "openai/gpt-oss-20b": [""]},
            llm_model="openai/gpt-oss-120b",
            llm_fallback_models=chain,
        )
        with pytest.raises(LLMError, match="empty answers"):
            await llm.complete("sys", "hi", agent="qa")
    finally:
        FakeModel.bind = original


def test_planning_provider_settings_are_separate_from_the_main_ones(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER_1", "Groq")
    monkeypatch.setenv("LLM_GROQ_API_KEY", "gsk-planning")
    s = Settings(env="test", auth_disabled=True, llm_provider="nvidia", llm_api_key="nvapi-main")
    assert s.llm_planning_provider == "groq" and s.planning_agents == {"planner", "architect"}
    p = s.planning_settings()
    assert (p.llm_provider, p.llm_api_key) == ("groq", "gsk-planning")
    assert model_chain(p) == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    # Groq's own limits, not the NVIDIA ones of the main settings
    assert (p.llm_requests_per_minute, p.llm_max_output_tokens, p.llm_parallel_calls) == (8, 6000, 1)
    assert p.request_token_budget() == 7000 and not p.planning_agents
    assert (s.llm_api_key, s.llm_requests_per_minute) == ("nvapi-main", 30)  # main settings untouched
    # same provider twice, or none: no routing
    assert not Settings(env="test", auth_disabled=True, llm_provider="groq", llm_planning_provider="groq").planning_agents
    monkeypatch.delenv("LLM_PROVIDER_1")
    assert not Settings(env="test", auth_disabled=True, llm_provider="nvidia").planning_agents


async def test_planning_agents_use_the_planning_provider_and_fall_back_to_the_main_one():
    class Client:
        def __init__(self, name, fail=False):
            self.name, self.fail, self.agents = name, fail, []

        async def complete_with_usage(self, system, user, *, agent, max_tokens=None):
            self.agents.append(agent)
            if self.fail:
                raise LLMError(f"{self.name} is down")
            return f"{self.name}:{agent}", {"input_tokens": 1, "output_tokens": 1}

    s = Settings(env="test", auth_disabled=True, llm_provider="nvidia", llm_planning_provider="groq")
    main, planning = Client("nemotron"), Client("groq")

    class Routed(llm_client.LazyChatLLM):
        def _get(self):
            return main

        def _get_planning(self):
            return planning

    llm = Routed(s)
    assert await llm.complete("s", "u", agent="planner") == "groq:planner"
    assert await llm.complete("s", "u", agent="architect") == "groq:architect"
    assert await llm.complete("s", "u", agent="developer") == "nemotron:developer"
    assert await llm.complete("s", "u", agent="qa") == "nemotron:qa"
    planning.fail = True
    assert await llm.complete("s", "u", agent="planner") == "nemotron:planner"  # Groq down: main model plans
    assert planning.agents == ["planner", "architect", "planner"] and main.agents == ["developer", "qa", "planner"]
