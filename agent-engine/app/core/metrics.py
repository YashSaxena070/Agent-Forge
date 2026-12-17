"""Prometheus metrics for the engine, read by Prometheus at GET /metrics.

Everything here is cheap to update and never raises: a metrics problem must not break a run.
Label values are small fixed sets (stages, agents, models, outcomes) so the series count stays low;
the only per-app label is on the deployed-app probe, which is bounded by the apps that are live.
"""

from __future__ import annotations

import time

from prometheus_client import Counter, Gauge, Histogram

# Stage and build times: seconds to an hour.
_STAGE_BUCKETS = (1, 5, 15, 30, 60, 120, 300, 600, 900, 1200, 1800, 2700, 3600)
# One model call: under a second (Groq) to several minutes (large reasoning models).
_LLM_BUCKETS = (0.5, 1, 2, 5, 10, 20, 30, 60, 90, 120, 180, 240, 300, 450, 600)

# Statuses after which a run's build is over (it may still be deployed later).
FINISHED = {"awaiting_approval", "deployed", "completed", "failed", "rejected", "cancelled"}


class Metrics:
    def __init__(self) -> None:
        # ── HTTP ────────────────────────────────────────────────────────────────
        self.http_latency = Histogram("agentforge_http_request_seconds", "HTTP latency", ["method", "route", "status"])

        # ── Runs ────────────────────────────────────────────────────────────────
        self.runs_started = Counter("agentforge_runs_started_total", "Pipeline runs started")
        self.runs_active = Gauge("agentforge_runs_active", "Runs executing right now")
        self.run_status = Counter("agentforge_run_status_total", "Runs entering each status", ["status"])
        self.stage_seconds = Histogram(
            "agentforge_run_stage_seconds", "Time a run spends in each stage", ["stage"], buckets=_STAGE_BUCKETS
        )
        self.build_seconds = Histogram(
            "agentforge_run_build_seconds",
            "Prompt to ready-for-approval (or failure), per run",
            ["outcome"],
            buckets=_STAGE_BUCKETS,
        )
        self.test_runs = Counter("agentforge_test_runs_total", "Sandbox test runs", ["stack", "result"])
        self.fix_rounds = Histogram(
            "agentforge_fix_rounds",
            "Fix rounds (tests, security, review) a run needed before packaging",
            buckets=(0, 1, 2, 3, 4, 5, 6, 8),
        )

        # ── LLM ─────────────────────────────────────────────────────────────────
        self.llm_calls = Counter(
            "agentforge_llm_calls_total",
            "Model calls; outcome is ok or why the model was skipped",
            ["provider", "model", "agent", "outcome"],
        )
        self.llm_seconds = Histogram(
            "agentforge_llm_call_seconds", "Model call time", ["provider", "model", "agent"], buckets=_LLM_BUCKETS
        )
        self.llm_tokens = Counter("agentforge_llm_tokens_total", "Tokens used", ["provider", "model", "direction"])
        self.llm_retries = Counter("agentforge_llm_retries_total", "Retries on the same model", ["model", "reason"])
        self.llm_planning_fallbacks = Counter(
            "agentforge_llm_planning_fallbacks_total", "Planning calls that fell back to the main provider", ["agent"]
        )

        # ── Deployments ─────────────────────────────────────────────────────────
        self.deploys = Counter("agentforge_deploys_total", "Deployments", ["target", "result"])
        self.deploy_seconds = Histogram(
            "agentforge_deploy_seconds",
            "Build + start + health check of a deployment",
            ["target"],
            buckets=(5, 10, 20, 30, 60, 90, 120, 180, 300, 600),
        )
        self.app_up = Gauge("agentforge_app_up", "1 if a deployed app answers its health check", ["app", "url"])
        self.app_seconds = Gauge(
            "agentforge_app_response_seconds", "Health check time of a deployed app", ["app", "url"]
        )
        self.apps_deployed = Gauge("agentforge_apps_deployed", "Apps currently deployed")

        self._entered: dict[str, tuple[str, float]] = {}  # run id -> (status, since)
        self._started: dict[str, float] = {}  # run id -> when its build started

    def status_changed(self, run_id: str, status: str) -> None:
        """Called on every status write: counts the status and times the stage that just ended."""
        now = time.monotonic()
        previous = self._entered.get(run_id)
        if previous and previous[0] == status:
            return  # e.g. testing -> testing (write tests, then run them)
        if previous:
            self.stage_seconds.labels(previous[0]).observe(now - previous[1])
        self.run_status.labels(status).inc()
        if status == "queued" or (status == "planning" and run_id not in self._started):
            self._started.setdefault(run_id, now)
        if status in FINISHED:
            started = self._started.pop(run_id, None)
            if started is not None and status in ("awaiting_approval", "failed"):
                self.build_seconds.labels("ready" if status == "awaiting_approval" else "failed").observe(now - started)
        if status in FINISHED and status != "awaiting_approval":
            self._entered.pop(run_id, None)  # nothing more to time until someone retries it
        else:
            # awaiting_approval is timed too: how long releases wait for a person
            self._entered[run_id] = (status, now)

    def llm_call(
        self,
        provider: str,
        model: str,
        agent: str,
        outcome: str,
        seconds: float | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        self.llm_calls.labels(provider, model, agent, outcome).inc()
        if seconds is not None:
            self.llm_seconds.labels(provider, model, agent).observe(seconds)
        if input_tokens:
            self.llm_tokens.labels(provider, model, "input").inc(input_tokens)
        if output_tokens:
            self.llm_tokens.labels(provider, model, "output").inc(output_tokens)


_METRICS: Metrics | None = None


def metrics() -> Metrics:
    """The process-wide metrics (prometheus_client registers each name once per process)."""
    global _METRICS
    if _METRICS is None:
        _METRICS = Metrics()
    return _METRICS


def safely(fn, *args, **kwargs) -> None:
    """Update a metric without ever letting it fail the caller."""
    try:
        fn(*args, **kwargs)
    except Exception:  # noqa: BLE001 - metrics are best effort
        pass
