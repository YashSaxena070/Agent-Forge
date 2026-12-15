"""Architect agent: decides the file layout inside the chosen stack."""

from __future__ import annotations

from app.agents.base import TEAM_PREAMBLE, AgentContext, as_json
from app.llm.client import complete_json
from app.pipeline.models import ArchitecturePlan, FilePlan, ProductSpec
from app.stacks.base import Stack

SYSTEM = f"""{TEAM_PREAMBLE}

ROLE: Software Architect.
Design the file layout for the application. Only list files the developers must WRITE;
the platform already provides the Dockerfile, server config, security middleware and baseline tests.
Keep it small: usually 4-12 files. Every page in the spec needs its own file.
For each file give a one-sentence purpose that names its key contents/sections."""


async def design(ctx: AgentContext, spec: ProductSpec, stack: Stack) -> ArchitecturePlan:
    await ctx.emit("agent.started", "architect", "Designing project structure", None)
    plan = await complete_json(
        ctx.llm,
        SYSTEM + "\n\n" + stack.developer_guide(),
        f"Product specification:\n{as_json(spec)}\n\n"
        f"Files the platform already provides (do not list them): {sorted(stack.protected)}",
        ArchitecturePlan,
        agent="architect",
        max_tokens=1500,
    )
    plan = enforce(plan, spec, stack, max_files=ctx.settings.max_files_per_app)
    await ctx.emit(
        "agent.completed",
        "architect",
        f"Planned {len(plan.files)} files",
        {"plan": plan.model_dump()},
    )
    return plan


def enforce(plan: ArchitecturePlan, spec: ProductSpec, stack: Stack, max_files: int) -> ArchitecturePlan:
    """Keep only writable paths, and guarantee every page + a stylesheet exists."""
    files: dict[str, FilePlan] = {}
    for f in plan.files:
        path = stack.normalize(f.path)
        if path and stack.is_writable(path):
            files.setdefault(path, FilePlan(path=path, purpose=f.purpose))

    for page in spec.pages:
        path = stack.page_file(page.path)
        files.setdefault(path, FilePlan(path=path, purpose=f"{page.name} page: {page.purpose}"))

    css = {"static": "site/css/styles.css", "node": "public/css/styles.css"}.get(stack.name, "app/static/css/styles.css")
    if not any(p.endswith(".css") for p in files):
        files[css] = FilePlan(path=css, purpose="Shared responsive stylesheet and design tokens")

    if stack.name == "node":
        files.setdefault(
            "src/app.js",
            FilePlan(path="src/app.js", purpose="Express app: createApp() with security, /health, JSON API, static pages"),
        )
        files.setdefault(
            "public/js/main.js",
            FilePlan(path="public/js/main.js", purpose="Browser script: nav toggle, forms and data via fetch('/api/...')"),
        )

    if stack.name == "fastapi":
        files.setdefault(
            "app/templates/base.html",
            FilePlan(path="app/templates/base.html", purpose="Base layout: head, nav, footer, content block"),
        )
        files.setdefault(
            "app/main.py",
            FilePlan(path="app/main.py", purpose="FastAPI app: routes for every page, forms, /health"),
        )

    ordered = sorted(files.values(), key=lambda f: _order(f.path))
    return ArchitecturePlan(files=ordered[:max_files], notes=plan.notes)


def _order(path: str) -> tuple[int, str]:
    if path.endswith(".css"):
        rank = 0
    elif path.endswith(".svg"):
        rank = 1
    elif path.startswith("src/") and path.endswith(".js"):
        rank = 2  # server code first: the browser script and pages call its API
    elif path.endswith(".js"):
        rank = 3
    elif path.endswith("base.html"):
        rank = 4
    elif path.endswith(".html"):
        rank = 5
    elif path.endswith("main.py"):
        rank = 7
    else:
        rank = 6
    return rank, path
