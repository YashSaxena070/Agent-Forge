"""Bring your own key: every user's runs call the model with that user's own provider and API key.

Keys are stored encrypted (AES-256-GCM, bound to the owner and slot) and are never sent back to the
browser: the API only returns which provider is set and the key's last four characters.

Two slots per user:
  main      used by every agent;
  planning  optional, a fast model for the short planning steps (planner, architect).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings
from app.core.logging import get_logger
from app.llm.client import LLM, PRESETS, PROVIDER_NAMES, LazyChatLLM, LLMError

if TYPE_CHECKING:
    from app.store.db import Database, LlmCredential

log = get_logger(__name__)

SLOTS = ("main", "planning")


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    name: str
    key_url: str | None
    free: bool
    note: str
    needs_endpoint: bool = False


# What the Settings page offers, in this order.
CATALOG: tuple[ProviderInfo, ...] = (
    ProviderInfo("gemini", "Google Gemini", "https://aistudio.google.com/apikey", True, "Free key with a daily quota."),
    ProviderInfo("groq", "Groq", "https://console.groq.com/keys", True, "Free key, very fast. Good for planning."),
    ProviderInfo("nvidia", "NVIDIA", "https://build.nvidia.com", True, "Free credits. Nemotron writes strong code."),
    ProviderInfo("openrouter", "OpenRouter", "https://openrouter.ai/keys", True, "One key for many models; some are free."),
    ProviderInfo("openai", "OpenAI", "https://platform.openai.com/api-keys", False, "Paid, pay per use."),
    ProviderInfo("anthropic", "Anthropic", "https://console.anthropic.com/settings/keys", False, "Paid, pay per use."),
    ProviderInfo("ollama", "Ollama", "https://ollama.com", True, "Models on your own machine, no key.", needs_endpoint=True),
)
CATALOG_BY_ID = {p.id: p for p in CATALOG}


class MissingApiKey(LLMError):
    """The run's owner has not added a model API key yet."""

    def __init__(self) -> None:
        super().__init__("No model API key yet. Add one in Settings (Model and API key), then retry this run.")


def mask(key: str) -> str:
    key = key.strip()
    return f"…{key[-4:]}" if len(key) > 8 else "…"


class KeyBox:
    """Encrypts users' keys at rest."""

    def __init__(self, settings: Settings) -> None:
        secret = settings.llm_keys_secret or settings.internal_api_token or self._local_secret(settings)
        self._aead = AESGCM(hashlib.sha256(b"agentforge/llm-keys/v1|" + secret.encode()).digest())

    @staticmethod
    def _local_secret(settings: Settings) -> str:
        """Development without INTERNAL_API_TOKEN: a random secret kept next to the workspaces."""
        path = Path(settings.workspace_dir).parent / ".llm-keys-secret"
        if path.exists():
            return path.read_text().strip()
        path.parent.mkdir(parents=True, exist_ok=True)
        value = secrets.token_urlsafe(48)
        path.write_text(value)
        log.warning("llm_keys.local_secret", path=str(path), hint="set INTERNAL_API_TOKEN or LLM_KEYS_SECRET")
        return value

    def seal(self, owner_id: str, slot: str, key: str) -> str:
        nonce = os.urandom(12)
        ct = self._aead.encrypt(nonce, key.encode(), f"{owner_id}|{slot}".encode())
        return "v1:" + base64.b64encode(nonce + ct).decode()

    def open(self, owner_id: str, slot: str, sealed: str) -> str:
        raw = base64.b64decode(sealed.removeprefix("v1:"))
        return self._aead.decrypt(raw[:12], raw[12:], f"{owner_id}|{slot}".encode()).decode()


class KeyService:
    """Finds the model client for a user: theirs, or the server's when the configuration allows it."""

    def __init__(self, settings: Settings, db: Database, shared: LLM, *, force_shared: bool = False) -> None:
        self.settings = settings
        self.db = db
        self.shared = shared
        # tests and offline demos inject their own LLM: every run uses it
        self.source = "server" if force_shared else settings.llm_key_source
        self.box = KeyBox(settings)
        self._cache: OrderedDict[tuple, LLM] = OrderedDict()

    # ── configuration ───────────────────────────────────────────────────
    @property
    def server_ready(self) -> bool:
        s = self.settings
        preset = PRESETS.get(s.llm_provider)
        return s.llm_provider == "fake" or bool(preset and (not preset.needs_key or s.llm_api_key))

    @property
    def custom_endpoints(self) -> bool:
        return self.settings.llm_allow_custom_endpoints

    def providers(self) -> list[dict]:
        return [
            {
                "id": p.id,
                "name": p.name,
                "keyUrl": p.key_url,
                "free": p.free,
                "note": p.note,
                "needsKey": PRESETS[p.id].needs_key,
                "needsEndpoint": p.needs_endpoint,
                "defaultModel": PRESETS[p.id].default_model,
                "defaultEndpoint": PRESETS[p.id].base_url if p.needs_endpoint else None,
            }
            for p in CATALOG
            if not p.needs_endpoint or self.custom_endpoints
        ]

    async def status(self, owner_id: str) -> dict:
        creds = await self.db.llm_credentials(owner_id) if self.source != "server" else {}

        def view(c: LlmCredential | None) -> dict | None:
            if c is None:
                return None
            return {
                "provider": c.provider,
                "providerName": PROVIDER_NAMES.get(c.provider, c.provider),
                "model": c.model or PRESETS[c.provider].default_model if c.provider in PRESETS else c.model,
                "customModel": bool(c.model),
                "endpoint": c.base_url,
                "keyHint": c.key_hint,
                "updatedAt": c.updated_at.isoformat() if c.updated_at else None,
            }

        own = creds.get("main") is not None
        server_fallback = self.source == "server" or (self.source == "either" and self.server_ready)
        return {
            "source": self.source,
            "ready": own or server_fallback,
            "usingServerKey": not own and server_fallback,
            "main": view(creds.get("main")),
            "planning": view(creds.get("planning")),
            "providers": self.providers(),
        }

    async def ready(self, owner_id: str) -> bool:
        return (await self.status(owner_id))["ready"]

    # ── saving ──────────────────────────────────────────────────────────
    async def save(
        self, owner_id: str, slot: str, provider: str, api_key: str | None, model: str | None, endpoint: str | None
    ) -> None:
        if self.source == "server":
            raise PermissionError("This server uses its own API key; personal keys are turned off.")
        info = CATALOG_BY_ID.get(provider)
        if info is None or (info.needs_endpoint and not self.custom_endpoints):
            raise ValueError("Choose one of the listed providers")
        existing = (await self.db.llm_credentials(owner_id)).get(slot)
        key = (api_key or "").strip().strip("\"'")
        if not key and existing and existing.provider == provider and existing.api_key_enc:
            key = self.box.open(owner_id, slot, existing.api_key_enc)  # changing only the model
        if PRESETS[provider].needs_key and not key:
            raise ValueError(f"Paste your {info.name} API key")
        endpoint = (endpoint or "").strip() or None if info.needs_endpoint else None
        if endpoint and not endpoint.startswith(("http://", "https://")):
            raise ValueError("The endpoint must start with http:// or https://")
        problem = await self.verify(provider, key, (model or "").strip() or None, endpoint, models=False)
        if problem:
            raise ValueError(problem)
        await self.db.put_llm_credential(
            owner_id,
            slot,
            provider=provider,
            model=(model or "").strip() or None,
            base_url=endpoint,
            api_key_enc=self.box.seal(owner_id, slot, key) if key else None,
            key_hint=mask(key) if key else None,
        )
        log.info("llm_keys.saved", owner=owner_id, slot=slot, provider=provider)

    async def remove(self, owner_id: str, slot: str) -> bool:
        return await self.db.delete_llm_credential(owner_id, slot)

    async def test(self, owner_id: str, slot: str) -> dict:
        cred = (await self.db.llm_credentials(owner_id)).get(slot)
        if cred is None:
            return {"ok": False, "message": "Nothing saved yet"}
        key = self.box.open(owner_id, slot, cred.api_key_enc) if cred.api_key_enc else None
        started = time.monotonic()
        problem = await self.verify(cred.provider, key, cred.model, cred.base_url, models=True)
        if problem:
            return {"ok": False, "message": problem}
        model = cred.model or PRESETS[cred.provider].default_model
        return {"ok": True, "message": f"{model} answered in {time.monotonic() - started:.1f} s"}

    async def verify(
        self, provider: str, key: str | None, model: str | None, endpoint: str | None, *, models: bool
    ) -> str | None:
        """None when the key works; otherwise a sentence saying what is wrong.

        Without `models` it only lists the provider's models, which proves the key and costs no quota.
        """
        from app.llm.check import Checker

        settings = self.settings.with_llm(provider, key, model, endpoint)
        lines: list[tuple[str, str]] = []

        class Quiet(Checker):
            def line(self, tag: str, text: str) -> None:
                lines.append((tag.strip(), text))

        def run() -> bool:
            checker = Quiet(settings, out=lambda _text: None)
            try:
                if not checker._check_key():
                    return False
                return not models or checker._check_model(model or PRESETS[provider].default_model)
            finally:
                checker.client.close()

        try:
            ok = await asyncio.wait_for(asyncio.to_thread(run), timeout=150)
        except TimeoutError:
            return "The provider did not answer in time. Try again in a minute."
        if ok:
            return None
        fail = next((text for tag, text in lines if tag == "FAIL"), "The key did not work")
        return fail.replace("API key rejected", "The provider rejected this key")[:400]

    # ── using ───────────────────────────────────────────────────────────
    async def llm_for(self, owner_id: str | None) -> LLM:
        if self.source == "server" or not owner_id:
            return self.shared
        creds = await self.db.llm_credentials(owner_id)
        main = creds.get("main")
        if main is None:
            if self.source == "either" and self.server_ready:
                return self.shared
            raise MissingApiKey()
        planning = creds.get("planning")
        cache_key = (owner_id, main.updated_at, planning.updated_at if planning else None)
        if cache_key in self._cache:
            self._cache.move_to_end(cache_key)
            return self._cache[cache_key]

        def secret(c: LlmCredential) -> str | None:
            return self.box.open(owner_id, c.slot, c.api_key_enc) if c.api_key_enc else None

        settings = self.settings.with_llm(main.provider, secret(main), main.model, main.base_url)
        if planning is not None and planning.provider != main.provider:
            settings.llm_planning_provider = planning.provider  # type: ignore[assignment]
            settings.llm_planning_api_key = secret(planning)
            settings.llm_planning_model = planning.model
        llm = LazyChatLLM(settings)
        # drop this user's older clients, keep the cache small
        for k in [k for k in self._cache if k[0] == owner_id]:
            del self._cache[k]
        self._cache[cache_key] = llm
        while len(self._cache) > 256:
            self._cache.popitem(last=False)
        return llm


class RunLLM:
    """The model client of one run's owner, looked up on first use (so a newly added key applies on retry)."""

    def __init__(self, keys: KeyService, db: Database, run_id: str) -> None:
        self.keys, self.db, self.run_id = keys, db, run_id
        self._llm: LLM | None = None

    async def _get(self) -> LLM:
        if self._llm is None:
            run = await self.db.get_run(self.run_id)
            self._llm = await self.keys.llm_for(run.owner_id if run else None)
        return self._llm

    async def complete(self, system: str, user: str, *, agent: str, max_tokens: int | None = None) -> str:
        return await (await self._get()).complete(system, user, agent=agent, max_tokens=max_tokens)

    async def complete_with_usage(
        self, system: str, user: str, *, agent: str, max_tokens: int | None = None
    ) -> tuple[str, dict]:
        inner = await self._get()
        fn = getattr(inner, "complete_with_usage", None)
        if fn is None:
            return await inner.complete(system, user, agent=agent, max_tokens=max_tokens), {
                "input_tokens": 0,
                "output_tokens": 0,
            }
        return await fn(system, user, agent=agent, max_tokens=max_tokens)
