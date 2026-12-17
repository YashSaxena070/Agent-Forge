"""Engine configuration, loaded from environment variables (or a .env file)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

CHARS_PER_TOKEN = 3.0  # conservative for code and English

LLMProvider = Literal["gemini", "groq", "nvidia", "ollama", "openrouter", "openai", "anthropic", "fake"]

# Defaults that depend on the provider, used unless the setting is given explicitly.
# NVIDIA's Nemotron models reason before answering (the reasoning counts as output), are large
# and slower per request, and the hosted API allows far more requests than the free tiers.
PROVIDER_DEFAULTS: dict[str, dict[str, int]] = {
    "nvidia": {
        "llm_requests_per_minute": 30,
        "llm_max_output_tokens": 16000,
        "llm_timeout_seconds": 300,
        "llm_parallel_calls": 4,
    },
}
# Reasoning models spend part of the answer budget thinking: give agents this much more room.
REASONING_HEADROOM = {"nvidia": 2.0}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True, populate_by_name=True
    )

    # ── Service ────────────────────────────────────────────────────────────
    env: Literal["development", "test", "production"] = "development"
    service_name: str = "agentforge-engine"
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:3000"]

    # ── Storage ────────────────────────────────────────────────────────────
    # SQLAlchemy URL (postgresql+asyncpg://user:pass@host:5432/db), or a hosted provider's plain URL
    # (postgresql://...?sslmode=require, e.g. Neon): the engine then uses its own database on that server.
    database_url: str = "sqlite+aiosqlite:///./data/engine.db"
    engine_database_name: str = "agentforge_engine"
    workspace_dir: Path = Path("./data/workspaces")

    # ── Identity (Spring Boot backend owns users, orgs, projects) ─────────
    backend_url: str = "http://localhost:8080"
    jwks_url: str | None = None
    jwt_issuer: str = "agentforge"
    jwt_audience: str = "agentforge-api"
    internal_api_token: str = Field(
        default="",
        description="Shared secret for service-to-service calls to the backend.",
    )
    auth_disabled: bool = Field(
        default=False,
        description="Development only: skip JWT checks and use a fixed local user.",
    )

    # ── LLM ────────────────────────────────────────────────────────────────
    # Whose API key pays for the model calls:
    #   user   = every user adds their own provider and key in Settings (bring your own key);
    #            a build cannot start until they have. The LLM_* keys below are not used for runs.
    #   either = the user's key when they saved one, otherwise the server's LLM_* key.
    #   server = the server's LLM_* key for everyone (single-user installs).
    llm_key_source: Literal["user", "either", "server"] = "user"
    # Encrypts the users' saved API keys. Empty = derived from INTERNAL_API_TOKEN.
    llm_keys_secret: str = ""
    # Let users point at their own endpoint (Ollama on their machine). Off by default: the engine
    # would call whatever URL a user types, including addresses inside your network.
    llm_allow_custom_endpoints: bool = False
    # Optional second provider for the short planning steps (spec and file plan), so a fast model
    # can plan while the main model writes the code. Falls back to the main model if it fails.
    llm_planning_provider: LLMProvider | None = Field(
        default=None, validation_alias=AliasChoices("LLM_PLANNING_PROVIDER", "LLM_PROVIDER_1")
    )
    llm_planning_api_key: str | None = Field(
        default=None, validation_alias=AliasChoices("LLM_PLANNING_API_KEY", "LLM_GROQ_API_KEY")
    )
    llm_planning_model: str | None = None
    llm_planning_agents: str = Field(
        default="planner,architect", description="Agents that use the planning provider, comma-separated."
    )
    llm_provider: LLMProvider = "gemini"
    llm_model: str | None = None
    llm_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "LLM_API_KEY",
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "GROQ_API_KEY",
            "OPENROUTER_API_KEY",
            "OPENAI_API_KEY",
            "ANTHROPIC_API_KEY",
        ),
    )
    llm_base_url: str | None = None
    llm_temperature: float = 0.2
    llm_max_output_tokens: int = Field(
        default=6000, description="Upper bound for one answer. Agents ask for less when they need less."
    )
    llm_max_request_tokens: int | None = Field(
        default=None,
        description="Prompt + answer limit for ONE request. Providers count the reserved answer size too. "
        "Empty = sensible default per provider (Groq free tier: 7000).",
    )
    llm_tokens_per_minute: int | None = Field(
        default=None,
        description="Client-side token throttle (TPM). Empty = default per provider (Groq free tier: 7500).",
    )
    llm_requests_per_minute: int = Field(
        default=8, description="Client-side throttle; free tiers are usually 10-30 RPM."
    )
    llm_parallel_calls: int = Field(
        default=1,
        ge=1,
        le=16,
        description="How many pages the developer writes at once. Free tiers: 1 (their per-minute limits "
        "would only queue the extra requests).",
    )
    llm_fallback_models: str | None = Field(
        default=None,
        description="Comma-separated models to switch to when the main model is overloaded (HTTP 503), out of "
        "quota or unavailable. Empty = provider default (Gemini: gemini-3.6-flash, gemini-3.5-flash-lite). "
        "'none' turns fallback off.",
    )
    llm_timeout_seconds: int = 180
    llm_max_retries: int = 5

    # ── Pipeline ───────────────────────────────────────────────────────────
    max_fix_iterations: int = 3
    review_min_score: int = 6
    max_concurrent_runs: int = 2
    max_files_per_app: int = 20

    # ── Sandbox (where generated tests run) ────────────────────────────────
    sandbox_mode: Literal["auto", "docker", "subprocess"] = "auto"
    sandbox_timeout_seconds: int = 300

    # ── Deployment ─────────────────────────────────────────────────────────
    deploy_port_range_start: int = 8100
    deploy_port_range_end: int = 8199
    deploy_health_timeout_seconds: int = 90
    # how often the engine checks that deployed apps still answer (agentforge_app_up); 0 turns it off
    app_probe_interval_seconds: int = Field(default=60, ge=0)
    # who sees the platform part of the Monitoring page (server, services, LLM providers): comma-separated
    # emails. Empty = every signed-in user (fine for a private install; set it on a shared server).
    monitoring_admin_emails: str = ""
    local_docker_public_host: str = "localhost"
    allow_local_deploy: bool = Field(
        default=True,
        description="Let users deploy to the Docker engine AgentForge itself runs on. "
        "Disable on shared multi-tenant servers.",
    )
    max_active_runs_per_user: int = 3

    # ── Preview (generated static sites, before deployment) ───────────────
    preview_secret: str = Field(
        default="",
        description="Signs preview links. Empty = derived from INTERNAL_API_TOKEN (or random per process).",
    )
    preview_ttl_seconds: int = 7200

    @field_validator("llm_provider", "llm_planning_provider", mode="before")
    @classmethod
    def _provider_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower() or None
        return value

    @property
    def planning_agents(self) -> set[str]:
        """Agents routed to the planning provider (empty when none is configured)."""
        if not self.llm_planning_provider or self.llm_planning_provider == self.llm_provider:
            return set()
        return {a.strip() for a in self.llm_planning_agents.split(",") if a.strip()}

    def planning_settings(self) -> Settings:
        """These settings, with the LLM part switched to the planning provider and its own defaults."""
        provider = self.llm_planning_provider
        assert provider, "no planning provider configured"
        return self.with_llm(provider, self.llm_planning_api_key, self.llm_planning_model)

    def with_llm(
        self, provider: str, api_key: str | None, model: str | None = None, base_url: str | None = None
    ) -> Settings:
        """These settings with a different provider, key and model (and that provider's defaults)."""
        defaults = PROVIDER_DEFAULTS.get(provider, {})
        llm = {
            "llm_provider": provider,
            "llm_api_key": api_key,
            "llm_model": model or None,
            "llm_base_url": base_url or None,
            "llm_fallback_models": None,
            "llm_max_request_tokens": None,
            "llm_tokens_per_minute": None,
            "llm_planning_provider": None,
            "llm_planning_api_key": None,
        }
        for name in ("llm_requests_per_minute", "llm_max_output_tokens", "llm_timeout_seconds", "llm_parallel_calls"):
            llm[name] = defaults.get(name, type(self).model_fields[name].default)
        data = {k: v for k, v in self.model_dump().items() if not k.startswith("llm_")}
        keep = ("llm_temperature", "llm_max_retries")
        data.update({k: getattr(self, k) for k in keep if hasattr(self, k)}, **llm)
        return type(self)(**data)

    @model_validator(mode="after")
    def _derive(self) -> Settings:
        for name, value in PROVIDER_DEFAULTS.get(self.llm_provider, {}).items():
            if name not in self.model_fields_set:
                setattr(self, name, value)
        if not self.jwks_url:
            self.jwks_url = f"{self.backend_url.rstrip('/')}/api/v1/auth/.well-known/jwks.json"
        if self.env == "production":
            if self.auth_disabled:
                raise ValueError("AUTH_DISABLED must not be set in production")
            if len(self.internal_api_token) < 32:
                raise ValueError("INTERNAL_API_TOKEN must be at least 32 characters in production")
        return self

    # ── LLM budgets ──────────────────────────────────────────────────────
    def request_token_budget(self) -> int:
        if self.llm_max_request_tokens:
            return self.llm_max_request_tokens
        return {"groq": 7000, "ollama": 8000, "openrouter": 32000}.get(self.llm_provider, 64000)

    def tokens_per_minute(self) -> int | None:
        if self.llm_tokens_per_minute:
            return self.llm_tokens_per_minute
        return {"groq": 7500}.get(self.llm_provider)

    def output_tokens(self, wanted: int) -> int:
        """Answer size for a call that would like `wanted` tokens."""
        wanted = int(wanted * REASONING_HEADROOM.get(self.llm_provider, 1.0))
        return max(512, min(wanted, self.llm_max_output_tokens, int(self.request_token_budget() * 0.5)))

    def context_chars(self, output_tokens: int, fixed_chars: int = 0) -> int:
        """How many characters of code/context fit next to the fixed prompt parts."""
        input_tokens = self.request_token_budget() - output_tokens - 300  # safety margin
        return max(2000, int(input_tokens * CHARS_PER_TOKEN) - fixed_chars)

    @property
    def small_context(self) -> bool:
        return self.request_token_budget() < 16000

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def db(self):
        from app.store.dburl import resolve

        return resolve(self.database_url, self.engine_database_name)


@lru_cache
def get_settings() -> Settings:
    return Settings()
