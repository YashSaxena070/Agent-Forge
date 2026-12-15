"""Reviewer agent: final code review against the spec before release."""

from __future__ import annotations

from app.agents.base import TEAM_PREAMBLE, AgentContext, as_json
from app.llm.client import complete_json
from app.pipeline.models import ProductSpec, ReviewReport, SecurityReport, TestReport
from app.stacks.base import Stack

SYSTEM = f"""{TEAM_PREAMBLE}

ROLE: Principal Engineer doing the release review.
Judge whether the app fulfils the spec and is ready for users: completeness of every page and
feature, content quality, visual consistency, accessibility, responsiveness, code quality.
Score 0-10. approved=true when score >= 7 and nothing important is missing.
Issues must be concrete and fixable (file + what to change). Do not nitpick."""


async def review(
    ctx: AgentContext,
    spec: ProductSpec,
    stack: Stack,
    tests: TestReport,
    security: SecurityReport,
) -> ReviewReport:
    await ctx.emit("agent.started", "reviewer", "Reviewing the release candidate", None)
    files = [rel for rel in ctx.workspace.files() if stack.is_writable(rel)]
    head = (
        f"Spec:\n{as_json(spec)}\n\nTests: {tests.total - tests.failed}/{tests.total} passing.\n"
        f"Security findings (non-blocking): {[f.model_dump() for f in security.findings][:10]}\n\n"
    )
    out = ctx.settings.output_tokens(1200)
    # leave room for the JSON schema appended by complete_json
    budget = ctx.settings.context_chars(out, fixed_chars=len(SYSTEM) + len(head) + 1500)
    report = await complete_json(
        ctx.llm,
        SYSTEM,
        head + f"Code:\n{ctx.workspace.snapshot(files, max_chars=budget)}",
        ReviewReport,
        agent="reviewer",
        max_tokens=out,
    )
    await ctx.emit(
        "agent.completed",
        "reviewer",
        f"Score {report.score}/10 - {'approved' if report.approved else 'changes requested'}",
        {"review": report.model_dump()},
    )
    return report
