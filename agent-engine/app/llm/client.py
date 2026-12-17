"""Provider-agnostic LLM client.

Most free/cheap providers (Google Gemini, Groq, OpenRouter, local Ollama) expose an
OpenAI-compatible endpoint, so one client covers them all. Anthropic uses its own SDK.

The client adds what agents need in production: a client-side request throttle
(free tiers are rate limited), retries with exponential backoff, token accounting,
and helpers that turn model output into validated JSON or files.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.metrics import metrics, safely

log = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ProviderPreset:
    base_url: str | None
    default_model: str
    needs_key: bool = True
    # Tried in order when the main model is overloaded, out of quota or unavailable.
    fallbacks: tuple[str, ...] = ()


# Model names change often; override with LLM_MODEL / LLM_FALLBACK_MODELS when a provider renames them.
PRESETS: dict[str, ProviderPreset] = {
    # Free API key from https://aistudio.google.com/apikey
    # Free-tier quotas are per model, and the newest Flash model is often overloaded (HTTP 503),
    # so older Flash / Flash-Lite models are kept as fallbacks.
    "gemini": ProviderPreset(
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        "gemini-flash-latest",
        fallbacks=("gemini-3.6-flash", "gemini-3.5-flash-lite"),
    ),
    # Free API key from https://console.groq.com/keys
    "groq": ProviderPreset(
        "https://api.groq.com/openai/v1", "openai/gpt-oss-120b", fallbacks=("openai/gpt-oss-20b",)
    ),
    # API key from https://build.nvidia.com (Nemotron 3 Ultra; Nemotron 3.5 Super when Ultra is busy)
    "nvidia": ProviderPreset(
        "https://integrate.api.nvidia.com/v1",
        "nvidia/nemotron-3-ultra-550b-a55b",
        fallbacks=("nvidia/nemotron-3.5-super-vl-120b-a12b",),
    ),
    # Runs on your own machine, no key: https://ollama.com
    "ollama": ProviderPreset("http://localhost:11434/v1", "qwen2.5-coder:7b", needs_key=False),
    # Free models are suffixed with ":free"
    "openrouter": ProviderPreset(
        "https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"
    ),
    "openai": ProviderPreset(None, "gpt-4.1-mini"),
    "anthropic": ProviderPreset(None, "claude-sonnet-5-5"),
}


class LLMError(RuntimeError):
    """Raised when the model cannot produce a usable answer."""


class LLM(Protocol):
    async def complete(self, system: str, user: str, *, agent: str, max_tokens: int | None = None) -> str: ...


class RateLimiter:
    """Simple async limiter: at most `rpm` request starts per rolling minute."""

    def __init__(self, rpm: int) -> None:
        self._interval = 60.0 / max(rpm, 1)
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait = self._next - now
            if wait > 0:
                await asyncio.sleep(wait)
            self._next = max(now, self._next) + self._interval


class TokenRateLimiter:
    """Keeps the tokens *requested* in any rolling minute under the provider's TPM limit.

    Providers such as Groq count the prompt plus the reserved answer size, so that is
    what gets booked here.
    """

    def __init__(self, tpm: int) -> None:
        self.tpm = tpm
        self._lock = asyncio.Lock()
        self._booked: list[tuple[float, int]] = []

    async def acquire(self, tokens: int) -> None:
        tokens = min(tokens, self.tpm)
        async with self._lock:
            while True:
                now = time.monotonic()
                self._booked = [(t, n) for t, n in self._booked if now - t < 60]
                used = sum(n for _, n in self._booked)
                if used + tokens <= self.tpm:
                    self._booked.append((now, tokens))
                    return
                oldest = self._booked[0][0]
                await asyncio.sleep(max(0.5, 60 - (now - oldest) + 0.2))


def estimate_tokens(*texts: str) -> int:
    from app.core.config import CHARS_PER_TOKEN

    return int(sum(len(t) for t in texts) / CHARS_PER_TOKEN) + 50


PROVIDER_NAMES = {
    "gemini": "Google Gemini",
    "groq": "Groq",
    "nvidia": "NVIDIA",
    "ollama": "Ollama",
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
}

CHECK_COMMAND = "docker compose exec engine python -m app.llm.check"


def model_chain(s: Settings) -> list[str]:
    """Main model first, then fallbacks (LLM_FALLBACK_MODELS, or the provider default)."""
    preset = PRESETS[s.llm_provider]
    raw = s.llm_fallback_models
    if raw is None:
        fallbacks = list(preset.fallbacks)
    elif raw.strip().lower() in ("none", "off", "false", "-"):
        fallbacks = []
    else:
        fallbacks = [m.strip() for m in raw.split(",") if m.strip()]
    chain: list[str] = []
    for name in [s.llm_model or preset.default_model, *fallbacks]:
        if name not in chain:
            chain.append(name)
    return chain


# ── Error classification ─────────────────────────────────────────────────────
# Kinds: too_large, auth, daily_quota, rate_limited, overloaded, model_unavailable, network, other

REASONS = {
    "too_large": "the request is too large for this model",
    "auth": "the API key was rejected",
    "daily_quota": "the daily free quota for this model is used up",
    "rate_limited": "too many requests per minute",
    "overloaded": "the provider's servers are overloaded (this is not your key)",
    "model_unavailable": "this model is not available to your key (renamed, retired or not on your plan)",
    "network": "could not reach the provider",
    "timeout": "did not answer within LLM_TIMEOUT_SECONDS",
    "empty": "returned an empty answer (a reasoning model can spend the whole answer budget thinking)",
    "other": "unexpected error",
}

# What may be tried again on the same model, and what moves on to the next model.
_RETRY_SAME = {"overloaded", "rate_limited", "network"}
# A model that timed out is likely to hang again: move on at once, and retry it only as the last resort.
_TRY_NEXT = {"overloaded", "rate_limited", "network", "timeout", "daily_quota", "model_unavailable"}
# Wait between retries on the same model (tests replace it to run instantly).
RETRY_WAIT = wait_exponential_jitter(initial=4, max=60)
# How long a model that failed is put to the back of the queue (seconds).
_COOLDOWN = {
    "overloaded": 300,
    "rate_limited": 60,
    "network": 60,
    "timeout": 300,
    "daily_quota": 3600,
    "model_unavailable": 86400,
    "empty": 120,
}

_AUTH_PHRASES = (
    "api key not valid",
    "api_key_",  # Google reason codes: API_KEY_INVALID, API_KEY_SERVICE_BLOCKED, ...
    "invalid api key",
    "invalid_api_key",
    "incorrect api key",
    "api key expired",
    "api key was reported as leaked",
    "unregistered callers",
    "has not been used in project",
    "service_disabled",
)


def status_of(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    return status if isinstance(status, int) else None


def classify(status: int | None, message: str) -> str:
    text = message.lower()
    compact = re.sub(r"[\s_-]+", "", text)
    if status == 413 or "request too large" in text or "context_length" in text or "maximum context length" in text:
        return "too_large"
    if status == 401 or any(p in text for p in _AUTH_PHRASES):
        return "auth"
    if status == 429:
        if "perday" in compact or "daily" in text:
            return "daily_quota"
        if re.search(r"limit:\s*0\b", text):  # model has no free quota on this plan
            return "model_unavailable"
        return "rate_limited"
    if status in (403, 404):
        return "model_unavailable"
    if status in (500, 502, 503, 504, 529):
        return "overloaded"
    if status in (408, 409, 425):
        return "network"
    if status is None:
        if any(k in text for k in ("overloaded", "high demand", "unavailable")):
            return "overloaded"
    return "other"


def classify_exception(exc: BaseException) -> str:
    kind = classify(status_of(exc), str(exc))
    if kind != "other" or status_of(exc) is not None:
        return kind
    name = type(exc).__name__.lower()
    if "timeout" in name or isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return "timeout"
    if "connection" in name:
        return "network"
    if "ratelimit" in name:
        return "rate_limited"
    if any(k in name for k in ("overloaded", "internalserver", "serviceunavailable")):
        return "overloaded"
    return "other"


def _too_large(exc: BaseException) -> bool:
    return classify_exception(exc) == "too_large"


def _is_retryable(exc: BaseException) -> bool:
    return classify_exception(exc) in _RETRY_SAME


def explain_failures(provider: str, failures: list[tuple[str, str, BaseException]]) -> str:
    """One readable message for the run page when every model failed."""
    name = PROVIDER_NAMES.get(provider, provider)
    kinds = {kind for _, kind, _ in failures}
    tried = "; ".join(
        f"{model}: {REASONS[kind]}" + (f" (HTTP {status_of(exc)})" if status_of(exc) else "")
        for model, kind, exc in failures
    )
    if kinds == {"overloaded"}:
        head = (
            f"{name} is overloaded right now: every model returned a server error. This is on {name}'s side "
            "and your API key works. Click Retry in a few minutes; the run continues from the step that failed."
        )
    elif "daily_quota" in kinds and kinds <= {"daily_quota", "model_unavailable"}:
        head = (
            "The free daily quota is used up for every model AgentForge tried. It resets once a day "
            "(Gemini: midnight Pacific time). Click Retry after that, or use another key or provider."
        )
    elif kinds == {"model_unavailable"}:
        head = "None of the configured models are available to your API key. Set LLM_MODEL in .env to one that is."
    elif kinds <= {"network", "timeout"} and "timeout" in kinds:
        head = (
            f"{name} did not answer in time (LLM_TIMEOUT_SECONDS). The provider is slow right now; "
            "click Retry in a few minutes, or raise LLM_TIMEOUT_SECONDS."
        )
    elif kinds == {"network"}:
        head = f"The engine could not reach {name}. Check its internet connection, then click Retry."
    elif "empty" in kinds and kinds <= {"empty", "daily_quota", "model_unavailable"}:
        head = (
            "The models that could answer returned empty answers. Click Retry; if it keeps happening, "
            "set LLM_MODEL to a model with a larger answer limit."
        )
    else:
        head = f"{name} could not answer with any of the configured models. Click Retry in a few minutes."
    return f"{head} Tried: {tried}. To test your key and each model, run: {CHECK_COMMAND}"


@dataclass
class ChatLLM:
    """Real LLM backed by LangChain chat models, with automatic fallback to other models."""

    settings: Settings
    _limiter: RateLimiter = field(init=False)
    _tokens: TokenRateLimiter | None = field(init=False)
    _chain: list[str] = field(init=False)
    _models: dict[str, object] = field(init=False)
    _cooldown: dict[str, float] = field(init=False)

    def __post_init__(self) -> None:
        s = self.settings
        preset = PRESETS[s.llm_provider]
        if preset.needs_key and not s.llm_api_key:
            raise LLMError(
                f"LLM_PROVIDER={s.llm_provider} needs an API key. Set LLM_API_KEY "
                "(or GEMINI_API_KEY / GROQ_API_KEY ...) or use LLM_PROVIDER=ollama."
            )
        self._limiter = RateLimiter(s.llm_requests_per_minute)
        tpm = s.tokens_per_minute()
        self._tokens = TokenRateLimiter(tpm) if tpm else None
        self._chain = model_chain(s)
        self._models = {}
        self._cooldown = {}
        self._model(self._chain[0])  # surface configuration errors at start-up
        log.info("llm.configured", provider=s.llm_provider, model=self._chain[0], fallbacks=self._chain[1:])

    def _build(self, name: str) -> object:
        s = self.settings
        if s.llm_provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                model=name,
                api_key=s.llm_api_key,
                temperature=s.llm_temperature,
                max_tokens=s.llm_max_output_tokens,
                timeout=s.llm_timeout_seconds,
                max_retries=0,
            )
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=name,
            api_key=s.llm_api_key or "not-needed",
            base_url=s.llm_base_url or PRESETS[s.llm_provider].base_url,
            temperature=s.llm_temperature,
            max_tokens=s.llm_max_output_tokens,
            timeout=s.llm_timeout_seconds,
            max_retries=0,
        )

    def _model(self, name: str) -> object:
        if name not in self._models:
            self._models[name] = self._build(name)
        return self._models[name]

    def _order(self) -> list[str]:
        """Healthy models in configured order, then recently failed ones (soonest recovered first)."""
        now = time.monotonic()
        ready = [m for m in self._chain if self._cooldown.get(m, 0.0) <= now]
        cooling = sorted((m for m in self._chain if m not in ready), key=lambda m: self._cooldown[m])
        return ready + cooling

    async def complete(self, system: str, user: str, *, agent: str, max_tokens: int | None = None) -> str:
        text, _ = await self.complete_with_usage(system, user, agent=agent, max_tokens=max_tokens)
        return text

    async def complete_with_usage(
        self, system: str, user: str, *, agent: str, max_tokens: int | None = None
    ) -> tuple[str, dict]:
        from langchain_core.messages import HumanMessage, SystemMessage

        s = self.settings
        budget = s.request_token_budget()
        prompt_tokens = estimate_tokens(system, user)
        answer_tokens = min(s.output_tokens(max_tokens or s.llm_max_output_tokens), budget - prompt_tokens)
        if answer_tokens < 400:
            raise LLMError(
                f"{agent}: the prompt (~{prompt_tokens} tokens) does not fit the {budget}-token request limit. "
                "Raise LLM_MAX_REQUEST_TOKENS if your model allows it, or use a model with a larger limit."
            )
        messages = [SystemMessage(content=system), HumanMessage(content=user)]
        provider = PROVIDER_NAMES.get(s.llm_provider, s.llm_provider)
        order = self._order()
        failures: list[tuple[str, str, BaseException]] = []
        for index, name in enumerate(order):
            last = index == len(order) - 1
            # Fail over quickly while other models remain; use every retry on the last one.
            attempts = s.llm_max_retries if last else min(3, s.llm_max_retries)
            try:
                result, seconds = await self._invoke(
                    name, messages, prompt_tokens, answer_tokens, attempts, retry_timeout=last
                )
            except Exception as exc:
                kind = classify_exception(exc)
                safely(metrics().llm_call, s.llm_provider, name, agent, kind)
                if kind == "too_large":
                    raise LLMError(
                        f"{agent}: {provider} rejected a {prompt_tokens}+{answer_tokens}-token request as too "
                        f"large. Lower LLM_MAX_REQUEST_TOKENS (now {budget}) to your model's per-request/TPM "
                        "limit, or switch to a model with higher limits."
                    ) from exc
                if kind == "auth":
                    raise LLMError(
                        f"{provider} rejected the API key (HTTP {status_of(exc) or '?'}): {str(exc)[:300]}. "
                        "Check LLM_API_KEY in .env, then run: docker compose up -d engine. "
                        f"To test the key, run: {CHECK_COMMAND}"
                    ) from exc
                if kind not in _TRY_NEXT:
                    raise
                failures.append((name, kind, exc))
                self._cooldown[name] = time.monotonic() + _COOLDOWN[kind]
                if not last:
                    log.warning("llm.fallback", agent=agent, model=name, reason=kind, next_model=order[index + 1])
                continue
            usage = getattr(result, "usage_metadata", None) or {}
            content = _text(result.content)
            self._record(name, agent, content, seconds, usage)
            log.info(
                "llm.call",
                agent=agent,
                model=name,
                seconds=round(seconds, 2),
                input_tokens=usage.get("input_tokens"),
                output_tokens=usage.get("output_tokens"),
            )
            if not content.strip() and _reasoning_model(name):
                # the model spent the whole answer budget thinking: ask once more with less reasoning
                log.warning("llm.empty_answer", agent=agent, model=name, output_tokens=usage.get("output_tokens"))
                try:
                    result, retry_seconds = await self._invoke(
                        name, messages, prompt_tokens, answer_tokens, 1, reasoning_effort="low"
                    )
                    content = _text(result.content)
                    usage = getattr(result, "usage_metadata", None) or {}
                    self._record(name, agent, content, retry_seconds, usage)
                except Exception as exc:  # noqa: BLE001 - judged below like an empty answer
                    safely(metrics().llm_call, self.settings.llm_provider, name, agent, classify_exception(exc))
                    log.warning("llm.empty_retry_failed", agent=agent, model=name, error=str(exc)[:200])
            if not content.strip():
                failures.append((name, "empty", LLMError(f"{agent}: model {name} returned an empty response")))
                self._cooldown[name] = time.monotonic() + _COOLDOWN["empty"]
                if not last:
                    log.warning("llm.fallback", agent=agent, model=name, reason="empty", next_model=order[index + 1])
                continue
            self._cooldown.pop(name, None)
            return content, {
                "input_tokens": usage.get("input_tokens", 0) or 0,
                "output_tokens": usage.get("output_tokens", 0) or 0,
            }
        raise LLMError(f"{agent}: " + explain_failures(s.llm_provider, failures)) from failures[-1][2]

    def _record(self, name: str, agent: str, content: str, seconds: float, usage: dict) -> None:
        safely(
            metrics().llm_call,
            self.settings.llm_provider,
            name,
            agent,
            "ok" if content.strip() else "empty",
            seconds,
            usage.get("input_tokens"),
            usage.get("output_tokens"),
        )

    async def _invoke(
        self,
        name: str,
        messages: list,
        prompt_tokens: int,
        answer_tokens: int,
        attempts: int,
        retry_timeout: bool = False,
        **options: object,
    ) -> tuple[object, float]:
        model = self._model(name).bind(max_tokens=answer_tokens, **options)  # type: ignore[attr-defined]
        timeouts = 0

        def retryable(exc: BaseException) -> bool:
            nonlocal timeouts
            if classify_exception(exc) == "timeout":
                # a hung model costs a whole LLM_TIMEOUT_SECONDS: give it one more chance only when it is the last
                timeouts += 1
                return retry_timeout and timeouts <= 1
            return _is_retryable(exc)

        def note(state: object) -> None:
            exc = state.outcome.exception() if state.outcome else None  # type: ignore[attr-defined]
            safely(metrics().llm_retries.labels(name, classify_exception(exc) if exc else "?").inc)
            log.warning(
                "llm.retry",
                model=name,
                attempt=state.attempt_number,  # type: ignore[attr-defined]
                reason=classify_exception(exc) if exc else "?",
                error=str(exc)[:200],
            )

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(max(1, attempts)),
            wait=RETRY_WAIT,
            retry=retry_if_exception(retryable),
            before_sleep=note,
            reraise=True,
        ):
            with attempt:
                await self._limiter.acquire()
                if self._tokens:
                    await self._tokens.acquire(prompt_tokens + answer_tokens)
                started = time.monotonic()
                result = await model.ainvoke(messages)
                return result, time.monotonic() - started
        raise LLMError("unreachable")  # pragma: no cover


def _text(content: object) -> str:
    if isinstance(content, list):  # some providers return content parts
        return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
    return str(content or "")


def _reasoning_model(name: str) -> bool:
    """Models that think before answering and accept `reasoning_effort` (OpenAI-compatible APIs)."""
    low = name.lower()
    return "gpt-oss" in low or low.startswith(("o1", "o3", "o4"))


Responder = Callable[[str, str, str], str | Awaitable[str]]


class LazyChatLLM:
    """Builds the real clients on first use, so the service starts even before a key is set.

    With a planning provider configured (LLM_PLANNING_PROVIDER), the planning agents use it and
    everything else uses the main provider. A planning call that fails falls back to the main one.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._inner: ChatLLM | None = None
        self._planning: ChatLLM | None = None

    def _get(self) -> ChatLLM:
        if self._inner is None:
            self._inner = ChatLLM(self.settings)
        return self._inner

    def _get_planning(self) -> ChatLLM:
        if self._planning is None:
            self._planning = ChatLLM(self.settings.planning_settings())
        return self._planning

    async def complete(self, system: str, user: str, *, agent: str, max_tokens: int | None = None) -> str:
        text, _ = await self.complete_with_usage(system, user, agent=agent, max_tokens=max_tokens)
        return text

    async def complete_with_usage(
        self, system: str, user: str, *, agent: str, max_tokens: int | None = None
    ) -> tuple[str, dict]:
        if agent in self.settings.planning_agents:
            try:
                return await self._get_planning().complete_with_usage(system, user, agent=agent, max_tokens=max_tokens)
            except Exception as exc:  # noqa: BLE001 - any failure here: let the main model plan instead
                safely(metrics().llm_planning_fallbacks.labels(agent).inc)
                log.warning(
                    "llm.planning_fallback",
                    agent=agent,
                    provider=self.settings.llm_planning_provider,
                    error=str(exc)[:300],
                )
        return await self._get().complete_with_usage(system, user, agent=agent, max_tokens=max_tokens)


class UsageTrackingLLM:
    """Per-run wrapper that records token usage through an async callback."""

    def __init__(self, inner: LLM, record: Callable[[str, int, int], Awaitable[None]]) -> None:
        self.inner = inner
        self.record = record

    async def complete(self, system: str, user: str, *, agent: str, max_tokens: int | None = None) -> str:
        fn = getattr(self.inner, "complete_with_usage", None)
        if fn is None:
            text = await self.inner.complete(system, user, agent=agent, max_tokens=max_tokens)
            await self.record(agent, 0, 0)
            return text
        text, usage = await fn(system, user, agent=agent, max_tokens=max_tokens)
        await self.record(agent, usage["input_tokens"], usage["output_tokens"])
        return text


class FakeLLM:
    """Deterministic LLM for tests and offline demos. `responder(agent, system, user)`."""

    def __init__(self, responder: Responder) -> None:
        self.responder = responder
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system: str, user: str, *, agent: str, max_tokens: int | None = None) -> str:
        self.calls.append((agent, user))
        out = self.responder(agent, system, user)
        if asyncio.iscoroutine(out):
            out = await out
        return out  # type: ignore[return-value]


# ── Output parsing helpers ───────────────────────────────────────────────────

_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.S)


def extract_json(text: str) -> object:
    """Pull the first JSON object out of a model response."""
    for m in _JSON_FENCE.finditer(text):
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    raise LLMError("no JSON object found in model output")


async def complete_json(
    llm: LLM, system: str, user: str, schema: type[T], *, agent: str, attempts: int = 3, max_tokens: int = 2048
) -> T:
    """Ask for JSON matching `schema`; feed validation errors back to the model."""
    prompt = (
        f"{user}\n\nRespond with ONLY a JSON object matching this JSON schema:\n"
        f"{json.dumps(schema.model_json_schema(), indent=None)}"
    )
    last_error = ""
    for _ in range(attempts):
        text = await llm.complete(system, prompt + last_error, agent=agent, max_tokens=max_tokens)
        try:
            return schema.model_validate(extract_json(text))
        except (LLMError, ValidationError, ValueError) as exc:
            last_error = (
                "\n\nYour previous answer was invalid:\n"
                f"{str(exc)[:1500]}\nReturn corrected JSON only."
            )
            log.warning("llm.json_invalid", agent=agent, error=str(exc)[:300])
    raise LLMError(f"{agent}: could not get valid JSON after {attempts} attempts")


_FILE_BLOCK = re.compile(
    r"^=== FILE: (?P<path>[^\n=]+?) ===[ \t]*\n(?P<body>.*?)^=== END FILE ===[ \t]*$",
    re.S | re.M,
)

FILE_FORMAT_INSTRUCTIONS = """Output every file you create or change in this exact format, and nothing else:

=== FILE: relative/path/to/file.ext ===
<complete file content>
=== END FILE ===

Rules: always output the COMPLETE file (never a diff or "..."), do not wrap files in markdown fences."""


EDIT_FORMAT_INSTRUCTIONS = """To change a few lines of a long file, output an EDIT block instead of the whole file:

=== EDIT: relative/path/to/file.ext ===
<<<<<<< SEARCH
exact lines copied from the current file (enough of them to be unique)
=======
the lines that replace them
>>>>>>> REPLACE
=== END EDIT ===

One EDIT block may hold several SEARCH/REPLACE pairs. Use EDIT only for files shown above, and
copy the SEARCH lines exactly as shown (never from a part marked as omitted or truncated)."""

_EDIT_BLOCK = re.compile(
    r"^=== EDIT: (?P<path>[^\n=]+?) ===[ \t]*\n(?P<body>.*?)^=== END EDIT ===[ \t]*$",
    re.S | re.M,
)
_SEARCH_REPLACE = re.compile(
    r"^<{5,9} SEARCH[ \t]*\n(?P<search>.*?)^={5,9}[ \t]*\n(?P<replace>.*?)^>{5,9} REPLACE[ \t]*$",
    re.S | re.M,
)


def parse_edits(text: str) -> dict[str, list[tuple[str, str]]]:
    """EDIT blocks by path: a list of (search, replace) pairs, in order."""
    edits: dict[str, list[tuple[str, str]]] = {}
    for m in _EDIT_BLOCK.finditer(text):
        path = m.group("path").strip().strip("`").lstrip("./")
        pairs = [(p.group("search"), p.group("replace")) for p in _SEARCH_REPLACE.finditer(m.group("body"))]
        edits.setdefault(path, []).extend(pairs)
    return edits


def apply_edits(content: str, pairs: list[tuple[str, str]]) -> tuple[str, int]:
    """Apply SEARCH/REPLACE pairs; returns (new content, pairs that could not be applied).

    A SEARCH must match exactly once. Models often re-indent copied lines, so when the exact
    text is not found, lines are compared with surrounding whitespace ignored.
    """
    failed = 0
    for search, replace in pairs:
        if search.strip() and content.count(search) == 1:
            content = content.replace(search, replace, 1)
            continue
        want = [ln.strip() for ln in search.strip("\n").splitlines()]
        lines = content.splitlines(keepends=True)
        hits = [
            i
            for i in range(len(lines) - len(want) + 1)
            if want and all(lines[i + k].strip() == want[k] for k in range(len(want)))
        ]
        if len(hits) != 1:
            failed += 1
            continue
        i = hits[0]
        new = replace if replace.endswith("\n") or not replace else replace + "\n"
        content = "".join(lines[:i]) + new + "".join(lines[i + len(want) :])
    return content, failed


def parse_files(text: str) -> dict[str, str]:
    files: dict[str, str] = {}
    for m in _FILE_BLOCK.finditer(text):
        path = m.group("path").strip().strip("`").lstrip("./")
        body = m.group("body")
        # tolerate models that wrap the body in ``` fences anyway
        fenced = re.match(r"^```[\w+-]*\n(.*)\n```\s*$", body, re.S)
        if fenced:
            body = fenced.group(1) + "\n"
        files[path] = body
    return files
