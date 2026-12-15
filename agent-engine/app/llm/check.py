"""Check the configured LLM provider, API key and models.

Run it inside the engine container, so it uses exactly the settings the agents use:

    docker compose exec engine python -m app.llm.check

It sends one tiny request per model (a few tokens of your quota) and explains every failure.
Exit code 0 when at least one model answers, 1 otherwise.
"""

from __future__ import annotations

import sys
import time

import httpx

from app.core.config import Settings
from app.llm.client import PRESETS, PROVIDER_NAMES, REASONS, classify, model_chain

ADVICE = {
    "auth": "Create a new key (Gemini: https://aistudio.google.com/apikey), put it in .env as LLM_API_KEY, "
    "then run: docker compose up -d engine",
    "overloaded": "Nothing to fix on your side. Wait a few minutes, or let runs use the fallback models.",
    "daily_quota": "Wait for the daily reset (Gemini: midnight Pacific time), or use another key or provider.",
    "rate_limited": "Lower LLM_REQUESTS_PER_MINUTE in .env.",
    "model_unavailable": "Remove this model from LLM_MODEL / LLM_FALLBACK_MODELS, or pick one your key can use.",
    "network": "Check the engine container's internet connection (proxy, firewall, DNS).",
}


def _mask(key: str) -> str:
    if len(key) <= 10:
        return f"({len(key)} characters)"
    return f"{key[:4]}...{key[-4:]} ({len(key)} characters)"


def _error_text(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:300]
    if isinstance(body, list) and body:
        body = body[0]
    if isinstance(body, dict):
        err = body.get("error", body)
        if isinstance(err, dict):
            parts = [str(err.get("message", "")), str(err.get("status", "")), str(err.get("code", ""))]
            details = err.get("details")
            if details:
                parts.append(str(details)[:400])
            return " ".join(p for p in parts if p)[:600]
        return str(err)[:600]
    return str(body)[:600]


class Checker:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None, out=print) -> None:
        self.s = settings
        self.out = out
        provider = settings.llm_provider
        self.provider_name = PROVIDER_NAMES.get(provider, provider)
        self.anthropic = provider == "anthropic"
        preset = PRESETS[provider]
        default_base = "https://api.anthropic.com/v1" if self.anthropic else "https://api.openai.com/v1"
        self.base = (settings.llm_base_url or preset.base_url or default_base).rstrip("/")
        self.key = settings.llm_api_key or ""
        self.needs_key = preset.needs_key
        headers = {"content-type": "application/json"}
        if self.anthropic:
            headers |= {"x-api-key": self.key.strip(), "anthropic-version": "2023-06-01"}
        elif self.key:
            headers["authorization"] = f"Bearer {self.key.strip()}"
        self.client = httpx.Client(headers=headers, timeout=60, transport=transport)

    def line(self, tag: str, text: str) -> None:
        self.out(f"[{tag:^4}] {text}")

    def run(self) -> int:
        s = self.s
        chain = model_chain(s)
        self.out(f"Provider : {self.provider_name} ({s.llm_provider})")
        self.out(f"Endpoint : {self.base}")
        self.out(f"API key  : {_mask(self.key) if self.key else '(not set)'}")
        self.out(f"Models   : {', '.join(chain)}  (first = main, others = fallbacks)")
        self.out("")

        if self.needs_key and not self.key:
            self.line("FAIL", "LLM_API_KEY is empty. Put your key in .env, then run: docker compose up -d engine")
            return 1
        if self.key != self.key.strip() or self.key[:1] in "\"'" or self.key[-1:] in "\"'":
            self.line("WARN", "The key has spaces or quotes around it. Remove them in .env.")

        if not self._check_key():
            return 1
        working = [m for m in chain if self._check_model(m)]
        self.out("")
        if working:
            self.out(f"Result: your key works. Models that answered: {', '.join(working)}.")
            if working[0] != chain[0]:
                self.out(f"Runs will use {working[0]} automatically while {chain[0]} is failing.")
            return 0
        self.out("Result: no model answered. See the advice above.")
        return 1

    def _check_key(self) -> bool:
        """Listing models costs no quota and proves the key is accepted."""
        try:
            resp = self.client.get(f"{self.base}/models")
        except httpx.HTTPError as exc:
            self.line("FAIL", f"Could not reach {self.base}: {exc}")
            self.out(f"       {ADVICE['network']}")
            return False
        if resp.status_code == 200:
            try:
                count = len(resp.json().get("data", []))
                self.line("OK", f"API key accepted ({count} models visible to it).")
            except ValueError:
                self.line("OK", "API key accepted.")
            return True
        kind = classify(resp.status_code, _error_text(resp))
        if kind == "auth" or resp.status_code in (400, 401, 403):
            self.line("FAIL", f"API key rejected (HTTP {resp.status_code}): {_error_text(resp)}")
            self.out(f"       {ADVICE['auth']}")
            return False
        # Some OpenAI-compatible servers have no /models endpoint; the model checks will tell.
        self.line("WARN", f"Could not list models (HTTP {resp.status_code}); testing the models directly.")
        return True

    def _check_model(self, model: str) -> bool:
        if self.anthropic:
            url = f"{self.base}/messages"
            body = {"model": model, "max_tokens": 64, "messages": [{"role": "user", "content": "Reply with OK."}]}
        else:
            url = f"{self.base}/chat/completions"
            body = {"model": model, "max_tokens": 256, "messages": [{"role": "user", "content": "Reply with OK."}]}
        started = time.monotonic()
        try:
            resp = self.client.post(url, json=body)
        except httpx.HTTPError as exc:
            self.line("FAIL", f"{model}: {REASONS['network']} ({exc})")
            return False
        seconds = time.monotonic() - started
        if resp.status_code == 200:
            self.line("OK", f"{model}: answered in {seconds:.1f}s")
            return True
        text = _error_text(resp)
        kind = classify(resp.status_code, text)
        self.line("FAIL", f"{model}: HTTP {resp.status_code} - {REASONS[kind]}")
        self.out(f"       {self.provider_name} said: {text[:300]}")
        if kind in ADVICE:
            self.out(f"       {ADVICE[kind]}")
        return False


def main() -> int:
    settings = Settings()
    status = Checker(settings).run()
    if settings.planning_agents:
        print(f"\n── Planning provider (used by: {', '.join(sorted(settings.planning_agents))}) ──")
        if Checker(settings.planning_settings()).run() != 0:
            print("Planning steps will fall back to the main provider until this works.")
    return status


if __name__ == "__main__":
    sys.exit(main())
