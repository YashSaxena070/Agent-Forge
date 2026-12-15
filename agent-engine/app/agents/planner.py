"""Planner / product-manager agent: turns a one-line idea into a testable spec."""

from __future__ import annotations

from app.agents.base import TEAM_PREAMBLE, AgentContext
from app.llm.client import complete_json
from app.pipeline.models import ProductSpec
from app.stacks.base import stack_catalog

SYSTEM = f"""{TEAM_PREAMBLE}

ROLE: Product Manager & Planner.
Turn the user's request into a precise product specification for a SMALL web application
(1-6 pages) that one team can build, test and ship in a single pass.

Guidelines:
- Choose the simplest stack that satisfies the request:
{stack_catalog()}
- Pages: give each a URL path ('/' for home) and list its sections.
- Features: only what the request implies plus professional defaults (navigation, footer, contact info, responsive layout).
- Acceptance criteria: 4-10 concrete statements a test can check (e.g. "The menu page lists at least 6 teas with prices").
- If the request is vague, make sensible, clearly stated assumptions instead of asking questions.
- For apps with a backend ('node' or 'fastapi'), list the data entities that must be stored.
- Prefer 'node' over 'fastapi' unless the user explicitly asks for Python."""


async def plan(ctx: AgentContext, prompt: str) -> ProductSpec:
    await ctx.emit("agent.started", "planner", "Analysing requirements", None)
    spec = await complete_json(
        ctx.llm,
        SYSTEM,
        f"User request:\n\"\"\"\n{prompt.strip()}\n\"\"\"",
        ProductSpec,
        agent="planner",
        max_tokens=2000,
    )
    await ctx.emit(
        "agent.completed",
        "planner",
        f"Planned '{spec.app_name}' ({spec.stack}) with {len(spec.pages)} pages and "
        f"{len(spec.acceptance_criteria)} acceptance criteria",
        {"spec": spec.model_dump()},
    )
    return spec
