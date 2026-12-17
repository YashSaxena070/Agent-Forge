"""Bring your own key: users' own model keys, stored encrypted, required before a build starts."""

from __future__ import annotations

import httpx
import pytest
from cryptography.exceptions import InvalidTag

from app.core.config import Settings
from app.llm.client import FakeLLM, LazyChatLLM
from app.llm.keys import KeyBox, KeyService, MissingApiKey, RunLLM
from app.main import create_app
from tests.fakes import ScriptedTeam
from tests.test_pipeline_e2e import settings  # noqa: F401 - fixture re-export

KEY = "gsk_live_example_key_1234567890WXYZ"
DEV = "00000000-0000-0000-0000-000000000001"  # the user when AUTH_DISABLED=true


def test_keybox_round_trip_is_bound_to_owner_and_slot(tmp_path):
    box = KeyBox(Settings(env="test", internal_api_token="t" * 40, workspace_dir=tmp_path / "ws"))
    sealed = box.seal("user-1", "main", KEY)
    assert KEY not in sealed and sealed.startswith("v1:")
    assert box.open("user-1", "main", sealed) == KEY
    with pytest.raises(InvalidTag):
        box.open("user-2", "main", sealed)  # another user's row cannot be swapped in
    with pytest.raises(InvalidTag):
        box.open("user-1", "planning", sealed)
    other = KeyBox(Settings(env="test", internal_api_token="u" * 40, workspace_dir=tmp_path / "ws"))
    with pytest.raises(InvalidTag):
        other.open("user-1", "main", sealed)


def test_keybox_without_secret_keeps_a_local_one(tmp_path):
    s = Settings(env="test", internal_api_token="", workspace_dir=tmp_path / "ws")
    sealed = KeyBox(s).seal("u", "main", KEY)
    assert KeyBox(s).open("u", "main", sealed) == KEY  # same secret after a restart


@pytest.fixture
def no_network(monkeypatch):
    calls: list[tuple] = []

    async def verify(self, provider, key, model, endpoint, *, models):
        calls.append((provider, key, model, endpoint, models))
        return "The provider rejected this key" if key == "bad" else None

    monkeypatch.setattr(KeyService, "verify", verify)
    return calls


async def test_builds_need_the_users_own_key(settings, no_network):  # noqa: F811
    app = create_app(settings)  # no injected LLM: bring-your-own-key mode
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            status = (await client.get("/api/v1/llm-keys")).json()
            assert status["source"] == "user" and status["ready"] is False and status["main"] is None
            assert {p["id"] for p in status["providers"]} >= {"gemini", "groq", "nvidia"}
            assert "ollama" not in {p["id"] for p in status["providers"]}  # custom endpoints are off

            r = await client.post("/api/v1/runs", json={"prompt": "Build a website for my tea cafe"})
            assert r.status_code == 412 and "API key" in r.json()["detail"]

            assert (await client.put("/api/v1/llm-keys/planning", json={"provider": "groq", "apiKey": KEY})).status_code == 422
            r = await client.put("/api/v1/llm-keys/main", json={"provider": "groq", "apiKey": "bad"})
            assert r.status_code == 422 and "rejected" in r.json()["detail"]
            r = await client.put("/api/v1/llm-keys/main", json={"provider": "ollama", "endpoint": "http://10.0.0.1:11434/v1"})
            assert r.status_code == 422

            r = await client.put("/api/v1/llm-keys/main", json={"provider": "groq", "apiKey": f"  {KEY} ", "model": ""})
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["ready"] is True and body["main"]["keyHint"] == "…WXYZ"
            assert body["main"]["model"] == "openai/gpt-oss-120b" and body["main"]["customModel"] is False
            assert KEY not in r.text

            # change only the model: the saved key is kept
            r = await client.put("/api/v1/llm-keys/main", json={"provider": "groq", "model": "openai/gpt-oss-20b"})
            assert r.status_code == 200 and r.json()["main"]["model"] == "openai/gpt-oss-20b"
            assert no_network[-1][1] == KEY
            # another provider needs its own key
            assert (await client.put("/api/v1/llm-keys/main", json={"provider": "gemini"})).status_code == 422

            keys: KeyService = app.state.services.deps.keys
            llm = await keys.llm_for(DEV)
            assert isinstance(llm, LazyChatLLM)
            assert llm.settings.llm_provider == "groq" and llm.settings.llm_api_key == KEY
            assert llm.settings.llm_model == "openai/gpt-oss-20b"
            assert await keys.llm_for(DEV) is llm  # cached until the key changes

            r = await client.put("/api/v1/llm-keys/planning", json={"provider": "gemini", "apiKey": "AIza-example-planning-key"})
            assert r.status_code == 200 and r.json()["planning"]["provider"] == "gemini"
            llm2 = await keys.llm_for(DEV)
            assert llm2 is not llm and llm2.settings.planning_agents == {"planner", "architect"}
            assert llm2.settings.planning_settings().llm_api_key == "AIza-example-planning-key"

            assert (await client.delete("/api/v1/llm-keys/main")).status_code == 204
            status = (await client.get("/api/v1/llm-keys")).json()
            assert status["ready"] is False and status["main"] is None and status["planning"] is None
            with pytest.raises(MissingApiKey):
                await keys.llm_for(DEV)

            info = (await client.get("/api/v1/system/info")).json()
            assert info["llmKeySource"] == "user"


async def test_either_mode_lends_the_server_key(tmp_path, no_network):
    s = Settings(
        env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path}/engine.db",
        workspace_dir=tmp_path / "ws",
        auth_disabled=True,
        llm_provider="groq",
        llm_api_key="server-key-0000",
        llm_key_source="either",
        app_probe_interval_seconds=0,
    )
    app = create_app(s)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            status = (await client.get("/api/v1/llm-keys")).json()
            assert status["ready"] is True and status["usingServerKey"] is True
            keys = app.state.services.deps.keys
            assert await keys.llm_for(DEV) is keys.shared
            await client.put("/api/v1/llm-keys/main", json={"provider": "nvidia", "apiKey": KEY})
            own = await keys.llm_for(DEV)
            assert own is not keys.shared and own.settings.llm_api_key == KEY


async def test_injected_llm_keeps_tests_and_demos_working(settings):  # noqa: F811
    app = create_app(settings, llm=FakeLLM(ScriptedTeam()))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            status = (await client.get("/api/v1/llm-keys")).json()
            assert status["source"] == "server" and status["ready"] is True
            r = await client.put("/api/v1/llm-keys/main", json={"provider": "groq", "apiKey": KEY})
            assert r.status_code == 409


async def test_run_llm_uses_the_run_owners_key(settings, no_network):  # noqa: F811
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        svc = app.state.services
        run = await svc.db.create_run(owner_id="someone", owner_email="a@b.c", prompt="x" * 20, status="queued")
        with pytest.raises(MissingApiKey):
            await RunLLM(svc.deps.keys, svc.db, run.id).complete("s", "u", agent="planner")
        await svc.deps.keys.save("someone", "main", "groq", KEY, None, None)
        resolved = await RunLLM(svc.deps.keys, svc.db, run.id)._get()
        assert resolved.settings.llm_api_key == KEY
