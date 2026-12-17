"""The multi-agent delivery pipeline as a LangGraph state machine.

    plan -> design -> develop -> write_tests -> test --pass--> security --clean--> review --ok--> package
                                                 ^  |fail          |blocking          |weak
                                                 |  v              v                  v
                                                 +-- fix <---------+------------------+
                                                 |  |same tests fail again after a fix
                                                 +-- review_tests (QA re-checks its own tests, once)
    package -> approval (human-in-the-loop interrupt)
                 |- deploy  -> deploy --ok--> END   (on failure: back to approval with the error)
                 |- revise  -> apply_feedback -> fix -> test ...
                 |- finish  -> completed (download only)
                 '- reject  -> rejected

Every step is checkpointed, so a run survives engine restarts and can be retried
from the step that failed (e.g. after an LLM rate-limit).
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents import architect, developer, devops, planner, reviewer, security, tester
from app.agents.base import AgentContext
from app.core.backend_client import BackendUnavailable
from app.core.config import Settings
from app.core.metrics import metrics, safely
from app.deploy.docker_deployer import DeployError, DeployTarget, DockerDeployer
from app.llm.client import LLM, UsageTrackingLLM
from app.llm.keys import KeyService, RunLLM
from app.pipeline.events import EventBus
from app.pipeline.models import ArchitecturePlan, ProductSpec, ReviewReport, SecurityReport, TestReport
from app.pipeline.workspace import Workspace
from app.sandbox.runner import SandboxRunner
from app.stacks.base import get_stack
from app.store.db import Database, RunStatus


class RunState(TypedDict, total=False):
    run_id: str
    prompt: str
    spec: dict
    plan: dict
    tests: dict
    security: dict
    review: dict
    fix_iterations: int
    review_rounds: int
    fix_reason: str
    fix_report: str
    allow_test_edits: bool
    failing_tests: list[str]
    prev_failing_tests: list[str]
    tests_reviewed: bool
    decision: dict
    deploy_error: str
    deployment: dict
    outcome: str
    error: str


TargetResolver = Callable[[str, str | None], Awaitable[DeployTarget]]
"""resolve(run_id, target_id) -> DeployTarget with decrypted credentials."""


@dataclass
class Deps:
    settings: Settings
    llm: LLM
    db: Database
    bus: EventBus
    sandbox: SandboxRunner
    deployer: DockerDeployer
    resolve_target: TargetResolver
    keys: KeyService | None = None  # bring your own key: each run uses its owner's model key

    def workspace(self, run_id: str) -> Workspace:
        return Workspace(self.settings.workspace_dir / run_id)

    def context(self, run_id: str) -> AgentContext:
        async def emit(type: str, agent: str, message: str, data: dict | None) -> None:
            await self.bus.emit(run_id, type, agent, message, data)

        async def record(agent: str, i: int, o: int) -> None:
            await self.db.add_usage(run_id, agent, i, o)

        return AgentContext(
            run_id=run_id,
            settings=self.settings,
            llm=UsageTrackingLLM(RunLLM(self.keys, self.db, run_id) if self.keys else self.llm, record),
            emit=emit,
            workspace=self.workspace(run_id),
        )


_DEPS: Deps | None = None


def set_deps(deps: Deps) -> None:
    global _DEPS
    _DEPS = deps


def deps() -> Deps:
    if _DEPS is None:
        raise RuntimeError("pipeline dependencies not initialised")
    return _DEPS


async def _status(state: RunState, status: RunStatus, *, data: dict[str, Any] | None = None, **fields: Any) -> None:
    await deps().db.update_run(state["run_id"], status=str(status), **fields)
    await deps().bus.emit(state["run_id"], "run.status", "system", str(status), {"status": str(status), **(data or {})})


FIX_GATES = {
    "failing tests": "test",
    "security findings": "security",
    "review comments": "review",
    "changes requested by the user": "feedback",
}
"""Which quality gate sent the run back to the developer, by fix reason (shown in the UI)."""


def _spec(state: RunState) -> ProductSpec:
    return ProductSpec.model_validate(state["spec"])


# ── nodes ────────────────────────────────────────────────────────────────────


async def plan_node(state: RunState) -> RunState:
    await _status(state, RunStatus.PLANNING)
    ctx = deps().context(state["run_id"])
    spec = await planner.plan(ctx, state["prompt"])
    stack = get_stack(spec.stack)
    for path, content in stack.scaffold(spec).items():
        ctx.workspace.write(path, content)
    await deps().db.update_run(state["run_id"], app_name=spec.app_name, stack=spec.stack, spec=spec.model_dump())
    return {"spec": spec.model_dump(), "fix_iterations": 0, "review_rounds": 0}


async def design_node(state: RunState) -> RunState:
    await _status(state, RunStatus.DESIGNING)
    spec = _spec(state)
    plan = await architect.design(deps().context(state["run_id"]), spec, get_stack(spec.stack))
    return {"plan": plan.model_dump()}


async def develop_node(state: RunState) -> RunState:
    await _status(state, RunStatus.CODING)
    spec = _spec(state)
    plan = ArchitecturePlan.model_validate(state["plan"])
    await developer.implement(deps().context(state["run_id"]), spec, plan, get_stack(spec.stack))
    return {}


async def write_tests_node(state: RunState) -> RunState:
    await _status(state, RunStatus.TESTING)
    spec = _spec(state)
    await tester.write_tests(deps().context(state["run_id"]), spec, get_stack(spec.stack))
    return {}


async def test_node(state: RunState) -> RunState:
    await _status(state, RunStatus.TESTING)
    d = deps()
    spec = _spec(state)
    stack = get_stack(spec.stack)
    await d.bus.emit(state["run_id"], "agent.started", "qa", "Running the test suite in the sandbox", None)
    report = await d.sandbox.run_tests(d.workspace(state["run_id"]), stack, state["run_id"])
    await d.db.update_run(state["run_id"], test_report=report.model_dump())
    verdict = "passed" if report.passed else "failed"
    safely(metrics().test_runs.labels(stack.name, verdict).inc)
    await d.bus.emit(
        state["run_id"],
        "tests.completed",
        "qa",
        f"Tests {verdict}: {report.total - report.failed}/{report.total} passing ({report.runner})",
        {"report": report.model_dump()},
    )
    update: RunState = {
        "tests": report.model_dump(),
        "failing_tests": failing_tests(report.output) if not report.passed else [],
        "prev_failing_tests": state.get("failing_tests", []),
    }
    if not report.passed:
        update.update(fix_reason="failing tests", fix_report=report.output, allow_test_edits=True)
    return update


_FAILED_TEST = re.compile(r"^(?:FAIL|ERROR): (test\S+.*)$|^FAILED \S*::(\S+)", re.M)


def failing_tests(output: str) -> list[str]:
    """Names of the failing tests in unittest or pytest output (used to notice a fix that changed nothing)."""
    return sorted({(m.group(1) or m.group(2)).strip() for m in _FAILED_TEST.finditer(output or "")})


async def review_tests_node(state: RunState) -> RunState:
    await _status(state, RunStatus.TESTING, data={"reason": "qa reviews tests that keep failing"})
    spec = _spec(state)
    await tester.review_tests(deps().context(state["run_id"]), spec, get_stack(spec.stack), state.get("fix_report", ""))
    return {"tests_reviewed": True}


async def fix_node(state: RunState) -> RunState:
    reason = state.get("fix_reason", "fix")
    await _status(
        state,
        RunStatus.FIXING,
        data={
            "reason": reason,
            "gate": FIX_GATES.get(reason, "test"),
            "attempt": state.get("fix_iterations", 0) + 1,
            "maxAttempts": deps().settings.max_fix_iterations,
        },
    )
    spec = _spec(state)
    await developer.fix(
        deps().context(state["run_id"]),
        spec,
        get_stack(spec.stack),
        reason=reason,
        report=state.get("fix_report", ""),
        allow_test_edits=state.get("allow_test_edits", False),
    )
    return {"fix_iterations": state.get("fix_iterations", 0) + 1}


async def security_node(state: RunState) -> RunState:
    await _status(state, RunStatus.SECURING)
    d = deps()
    spec = _spec(state)
    report = security.scan(d.workspace(state["run_id"]), get_stack(spec.stack))
    await d.db.update_run(state["run_id"], security_report=report.model_dump())
    blocking = report.blocking
    await d.bus.emit(
        state["run_id"],
        "security.completed",
        "security",
        f"{len(report.findings)} finding(s), {len(blocking)} blocking",
        {"report": report.model_dump()},
    )
    update: RunState = {"security": report.model_dump()}
    if blocking:
        lines = "\n".join(f"- [{f.rule}] {f.file}:{f.line} {f.message}" for f in blocking)
        update.update(fix_reason="security findings", fix_report=lines, allow_test_edits=False)
    return update


async def review_node(state: RunState) -> RunState:
    await _status(state, RunStatus.REVIEWING)
    spec = _spec(state)
    report = await reviewer.review(
        deps().context(state["run_id"]),
        spec,
        get_stack(spec.stack),
        TestReport.model_validate(state["tests"]),
        SecurityReport.model_validate(state.get("security") or {}),
    )
    await deps().db.update_run(state["run_id"], review=report.model_dump())
    update: RunState = {"review": report.model_dump()}
    if report.score < deps().settings.review_min_score and report.issues:
        update.update(
            fix_reason="review comments",
            fix_report="\n".join(f"- {i}" for i in report.issues),
            allow_test_edits=False,
            review_rounds=state.get("review_rounds", 0) + 1,
        )
    return update


async def package_node(state: RunState) -> RunState:
    await _status(state, RunStatus.PACKAGING)
    spec = _spec(state)
    tests = TestReport.model_validate(state["tests"]) if state.get("tests") else None
    await devops.package(deps().context(state["run_id"]), spec, get_stack(spec.stack), tests)
    safely(metrics().fix_rounds.observe, state.get("fix_iterations", 0))
    return await _request_approval(state, None)


async def _request_approval(state: RunState, deploy_error: str | None) -> RunState:
    await _status(state, RunStatus.AWAITING_APPROVAL)
    tests = state.get("tests") or {}
    await deps().bus.emit(
        state["run_id"],
        "approval.required",
        "system",
        "Release candidate ready. Review it, then deploy, request changes or reject."
        if not deploy_error
        else f"Deployment failed: {deploy_error.splitlines()[0][:300]}",
        {
            "tests": {"passed": tests.get("passed"), "total": tests.get("total"), "failed": tests.get("failed")},
            "review": state.get("review"),
            "deployError": deploy_error,
        },
    )
    return {"deploy_error": deploy_error or ""}


async def approval_node(state: RunState) -> RunState:
    decision = interrupt(
        {
            "question": "Approve release?",
            "options": ["deploy", "revise", "finish", "reject"],
            "deployError": state.get("deploy_error") or None,
        }
    )
    return {"decision": decision or {}}


async def apply_feedback_node(state: RunState) -> RunState:
    feedback = (state.get("decision") or {}).get("feedback") or ""
    await deps().bus.emit(state["run_id"], "approval.revise", "user", f"Changes requested: {feedback[:500]}", None)
    return {
        "fix_reason": "changes requested by the user",
        "fix_report": feedback,
        "allow_test_edits": True,
        "fix_iterations": 0,
        "review_rounds": 1,  # user feedback replaces the automatic review loop
        "tests_reviewed": False,
        "failing_tests": [],
    }


async def deploy_node(state: RunState) -> RunState:
    await _status(state, RunStatus.DEPLOYING)
    d = deps()
    decision = state.get("decision") or {}
    spec = _spec(state)
    stack = get_stack(spec.stack)
    run = await d.db.get_run(state["run_id"])
    # make container names unique per project so two users' "tea-cafe" never collide
    scope = (run.project_id or run.owner_id or "x").replace("-", "")[:8] if run else "x"
    release_spec = spec.model_copy(update={"slug": f"{spec.slug[:30]}-{scope}"})
    loop = asyncio.get_running_loop()

    def on_progress(msg: str) -> None:
        asyncio.run_coroutine_threadsafe(d.bus.emit(state["run_id"], "deploy.progress", "devops", msg, None), loop)

    started, kind = time.monotonic(), "local" if decision.get("targetId") in (None, "", "local") else "remote"
    try:
        target = await d.resolve_target(state["run_id"], decision.get("targetId"))
        await d.bus.emit(state["run_id"], "agent.started", "devops", f"Deploying to {target.name}", target.redacted())
        deployment = await asyncio.to_thread(
            d.deployer.deploy,
            d.workspace(state["run_id"]),
            release_spec,
            stack,
            target,
            state["run_id"],
            decision.get("hostPort"),
            on_progress,
        )
    except (DeployError, PermissionError, LookupError, BackendUnavailable) as exc:
        safely(metrics().deploys.labels(kind, "failed").inc)
        await d.bus.emit(state["run_id"], "deploy.failed", "devops", str(exc)[:2000], None)
        return await _request_approval(state, str(exc))

    safely(metrics().deploys.labels(kind, "success").inc)
    safely(metrics().deploy_seconds.labels(kind).observe, time.monotonic() - started)
    await d.db.update_run(state["run_id"], deployment=deployment.model_dump(), status=str(RunStatus.DEPLOYED))
    await d.bus.emit(
        state["run_id"], "deploy.completed", "devops", f"Deployed: {deployment.url}", deployment.model_dump()
    )
    await d.bus.emit(state["run_id"], "run.status", "system", "deployed", {"status": "deployed"})
    return {"deployment": deployment.model_dump(), "outcome": "deployed", "deploy_error": ""}


async def finish_node(state: RunState) -> RunState:
    await _status(state, RunStatus.COMPLETED)
    await deps().bus.emit(state["run_id"], "run.completed", "system", "Finished without deployment (download available)", None)
    return {"outcome": "completed"}


async def reject_node(state: RunState) -> RunState:
    await _status(state, RunStatus.REJECTED)
    return {"outcome": "rejected"}


async def failed_node(state: RunState) -> RunState:
    reason = state.get("fix_reason") or "quality gate"
    msg = f"Stopped after {state.get('fix_iterations', 0)} fix attempts: {reason} still not resolved"
    await _status(state, RunStatus.FAILED, error=msg)
    await deps().bus.emit(state["run_id"], "run.failed", "system", msg, None)
    return {"outcome": "failed", "error": msg}


# ── routing ──────────────────────────────────────────────────────────────────


def _can_fix(state: RunState) -> bool:
    return state.get("fix_iterations", 0) < deps().settings.max_fix_iterations


def after_test(state: RunState) -> Literal["security", "fix", "review_tests", "failed"]:
    if state["tests"]["passed"]:
        return "security"
    # a developer fix that leaves exactly the same tests failing usually means the tests are wrong
    failing = state.get("failing_tests") or []
    stuck = state.get("fix_iterations", 0) >= 1 and failing and failing == state.get("prev_failing_tests")
    if stuck and not state.get("tests_reviewed"):
        return "review_tests"
    return "fix" if _can_fix(state) else "failed"


def after_security(state: RunState) -> Literal["review", "fix", "failed"]:
    blocking = [f for f in (state.get("security") or {}).get("findings", []) if f["severity"] == "high"]
    if not blocking:
        return "review"
    return "fix" if _can_fix(state) else "failed"


def after_review(state: RunState) -> Literal["package", "fix"]:
    review = ReviewReport.model_validate(state["review"])
    weak = review.score < deps().settings.review_min_score and review.issues
    # one automatic improvement round, only while the fix budget lasts
    if weak and state.get("review_rounds", 0) == 1 and state.get("fix_reason") == "review comments" and _can_fix(state):
        return "fix"
    return "package"


def after_approval(state: RunState) -> Literal["deploy", "apply_feedback", "finish", "reject"]:
    action = (state.get("decision") or {}).get("action")
    return {
        "deploy": "deploy",
        "revise": "apply_feedback",
        "finish": "finish",
        "reject": "reject",
    }.get(action, "reject")  # type: ignore[return-value]


def after_deploy(state: RunState) -> Literal["approval", "__end__"]:
    return END if state.get("outcome") == "deployed" else "approval"


def build_graph() -> StateGraph:
    g = StateGraph(RunState)
    g.add_node("plan", plan_node)
    g.add_node("design", design_node)
    g.add_node("develop", develop_node)
    g.add_node("write_tests", write_tests_node)
    g.add_node("test", test_node)
    g.add_node("fix", fix_node)
    g.add_node("review_tests", review_tests_node)
    g.add_node("security", security_node)
    g.add_node("review", review_node)
    g.add_node("package", package_node)
    g.add_node("approval", approval_node)
    g.add_node("apply_feedback", apply_feedback_node)
    g.add_node("deploy", deploy_node)
    g.add_node("finish", finish_node)
    g.add_node("reject", reject_node)
    g.add_node("failed", failed_node)

    g.add_edge(START, "plan")
    g.add_edge("plan", "design")
    g.add_edge("design", "develop")
    g.add_edge("develop", "write_tests")
    g.add_edge("write_tests", "test")
    g.add_conditional_edges("test", after_test)
    g.add_edge("fix", "test")
    g.add_edge("review_tests", "test")
    g.add_conditional_edges("security", after_security)
    g.add_conditional_edges("review", after_review)
    g.add_edge("package", "approval")
    g.add_conditional_edges("approval", after_approval)
    g.add_edge("apply_feedback", "fix")
    g.add_conditional_edges("deploy", after_deploy)
    g.add_edge("finish", END)
    g.add_edge("reject", END)
    g.add_edge("failed", END)
    return g
