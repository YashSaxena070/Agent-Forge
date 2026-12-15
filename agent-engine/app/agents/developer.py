"""Developer agent: writes application code, and fixes it when a gate fails."""

from __future__ import annotations

import asyncio

from app.agents.base import TEAM_PREAMBLE, AgentContext
from app.agents.testreport import failure_digest
from app.llm.client import (
    EDIT_FORMAT_INSTRUCTIONS,
    FILE_FORMAT_INSTRUCTIONS,
    LLMError,
    apply_edits,
    parse_edits,
    parse_files,
)
from app.pipeline.models import ArchitecturePlan, FilePlan, ProductSpec
from app.stacks.base import Stack
from app.stacks.test_helpers import HTMLUTIL_API, HTMLUTIL_PATH

SYSTEM = f"""{TEAM_PREAMBLE}

ROLE: Senior Full-Stack Developer.
Write complete, polished, production-ready files. Real content (realistic copy, menu items,
prices, opening hours...) - never lorem ipsum or TODOs. Consistent design across pages,
using the shared stylesheet's classes. Accessible and responsive.

{FILE_FORMAT_INSTRUCTIONS}"""

FIX_SYSTEM = f"""{TEAM_PREAMBLE}

ROLE: Senior Developer on bug-fix duty.
You receive the current code and a problem report (failing tests, security findings,
review comments or user feedback). Make the smallest set of changes that resolves every
problem while keeping the app working. Output ONLY the files you change.

{FILE_FORMAT_INSTRUCTIONS}
(EDIT blocks, below, are the one exception to "complete file".)

{EDIT_FORMAT_INSTRUCTIONS}"""


def _is_page(f: FilePlan) -> bool:
    """Pages and images only need the shared files, not each other, so they can be written in parallel."""
    return f.path.endswith((".html", ".svg")) and not f.path.endswith("base.html")


def _batches(files: list[FilePlan], small: bool) -> list[list[FilePlan]]:
    """Group files per model call. Small-context models get one file per call."""
    if small:
        return [[f] for f in files]
    batches: list[list[FilePlan]] = []
    current: list[FilePlan] = []
    for f in files:
        heavy = f.path.endswith((".py", "styles.css")) or f.path.endswith("base.html")
        if heavy:
            if current:
                batches.append(current)
                current = []
            batches.append([f])
            continue
        current.append(f)
        if len(current) == 2:
            batches.append(current)
            current = []
    if current:
        batches.append(current)
    return batches


def spec_brief(spec: ProductSpec) -> str:
    """Compact plain-text spec (JSON with indentation costs ~2x the tokens)."""
    pages = "\n".join(f"- {p.path} {p.name}: {p.purpose}" + (f" (sections: {', '.join(p.sections)})" if p.sections else "") for p in spec.pages)
    lines = [
        f"App: {spec.app_name} ({spec.stack})",
        f"Summary: {spec.summary}",
        f"Style: {spec.style}" if spec.style else "",
        f"Pages:\n{pages}",
        "Features: " + "; ".join(spec.features) if spec.features else "",
        "Data: " + "; ".join(f"{e.name}({', '.join(e.fields)})" for e in spec.entities) if spec.entities else "",
        "Acceptance criteria:\n" + "\n".join(f"- {c}" for c in spec.acceptance_criteria),
    ]
    return "\n".join(line for line in lines if line)


def _context_paths(ctx: AgentContext, stack: Stack) -> list[str]:
    """Files every developer call should see: shared styles, scripts, base layout."""
    keep = []
    for rel in ctx.workspace.files():
        if rel.endswith((".css", ".js")) or rel.endswith("base.html") or rel == "app/db.py" or rel == "app/security.py":
            keep.append(rel)
    return keep


def _write_allowed(ctx: AgentContext, stack: Stack, files: dict[str, str], *, allow_tests: bool) -> list[str]:
    written = []
    for path, content in files.items():
        norm = stack.normalize(path)
        if not norm or not stack.is_writable(norm, allow_tests=allow_tests):
            continue
        if len(content.encode()) > stack.max_file_bytes:
            continue
        ctx.workspace.write(norm, content)
        written.append(norm)
    return written


async def implement(ctx: AgentContext, spec: ProductSpec, plan: ArchitecturePlan, stack: Stack) -> list[str]:
    await ctx.emit("agent.started", "developer", f"Implementing {len(plan.files)} files", None)
    written: list[str] = []
    settings = ctx.settings
    system = SYSTEM + "\n\n" + stack.developer_guide()
    brief = spec_brief(spec)
    plan_text = "\n".join(f"- {f.path}: {f.purpose}" for f in plan.files)
    out_tokens = settings.output_tokens(6000)

    async def write_batch(batch: list[FilePlan], existing: str | None = None) -> None:
        targets = [f.path for f in batch]
        for _attempt in range(2):
            fixed = len(system) + len(brief) + len(plan_text) + 400
            shared = existing
            if shared is None:
                shared = ctx.workspace.snapshot(
                    _context_paths(ctx, stack), max_chars=settings.context_chars(out_tokens, fixed_chars=fixed)
                )
            user = (
                f"Product specification:\n{brief}\n\n"
                f"Full file plan:\n{plan_text}\n\n"
                f"Already written shared files (reuse their class names, ids and structure):\n"
                f"{shared or '(none yet)'}\n\n"
                f"Now write these files: {', '.join(targets)}"
            )
            out = await ctx.llm.complete(system, user, agent="developer", max_tokens=out_tokens)
            got = _write_allowed(ctx, stack, parse_files(out), allow_tests=False)
            written.extend(got)
            missing = [t for t in targets if t not in got]
            if not missing:
                break
            targets = missing
        done = [f.path for f in batch if ctx.workspace.exists(f.path)]
        await ctx.emit("agent.progress", "developer", f"Wrote {', '.join(done)}", None)

    # shared files first, in plan order: every page builds on the stylesheet, scripts and base layout
    for batch in _batches([f for f in plan.files if not _is_page(f)], settings.small_context):
        await write_batch(batch)
    # then the pages, several at a time when the provider allows it; they all see the same shared files
    pages = _batches([f for f in plan.files if _is_page(f)], settings.small_context)
    if pages:
        fixed = len(system) + len(brief) + len(plan_text) + 400
        shared = ctx.workspace.snapshot(
            _context_paths(ctx, stack), max_chars=settings.context_chars(out_tokens, fixed_chars=fixed)
        )
        limit = asyncio.Semaphore(settings.llm_parallel_calls)

        async def bounded(batch: list[FilePlan]) -> None:
            async with limit:
                await write_batch(batch, shared)

        # a failure (or the run being cancelled) cancels the pages still being written
        try:
            async with asyncio.TaskGroup() as group:
                for batch in pages:
                    group.create_task(bounded(batch))
        except ExceptionGroup as group_error:
            # report the first failure as itself (e.g. an LLMError the run page can explain)
            first = group_error.exceptions[0]
            while isinstance(first, ExceptionGroup):
                first = first.exceptions[0]
            raise first from None
    missing_pages = [f.path for f in plan.files if not ctx.workspace.exists(f.path)]
    if missing_pages:
        raise LLMError(f"developer could not produce: {', '.join(missing_pages)}")
    await ctx.emit("agent.completed", "developer", f"Implemented {len(set(written))} files", {"files": sorted(set(written))})
    return sorted(set(written))


def _fix_context(ctx: AgentContext, stack: Stack, report: str, allow_tests: bool) -> list[str]:
    """Files ordered by relevance to the problem: the ones it mentions come first."""
    files = ctx.workspace.files()
    low = report.lower()

    def mentioned(rel: str) -> bool:
        name = rel.rsplit("/", 1)[-1].lower()
        stem = name.rsplit(".", 1)[0]
        return rel.lower() in low or name in low or (len(stem) > 3 and f"/{stem}" in low)

    writable = [r for r in files if stack.is_writable(r, allow_tests=allow_tests)]
    tests = [r for r in writable if r == stack.feature_test_path]
    first = [r for r in writable if mentioned(r) and r not in tests]
    shared = [r for r in writable if r not in first and (r.endswith((".css", ".js")) or r.endswith(("base.html", "main.py")))]
    rest = [r for r in writable if r not in first and r not in shared and r not in tests]
    references = [
        r
        for r in files
        if r in stack.protected and r.startswith(("tests/", "app/")) and mentioned(r) and r != HTMLUTIL_PATH
    ]
    return first + references + shared + rest + tests


async def fix(
    ctx: AgentContext,
    spec: ProductSpec,
    stack: Stack,
    *,
    reason: str,
    report: str,
    allow_test_edits: bool,
) -> list[str]:
    await ctx.emit("agent.started", "developer", f"Fixing: {reason}", None)
    settings = ctx.settings
    system = FIX_SYSTEM + "\n\n" + stack.developer_guide()
    brief = spec_brief(spec)
    out_tokens = settings.output_tokens(6000)
    report_room = max(1500, int(settings.context_chars(out_tokens) * 0.3))
    if reason == "failing tests":
        # the failing tests' code next to their failures, not a log listing every passing test
        tests = stack.feature_test_path
        source = ctx.workspace.read(tests) if ctx.workspace.exists(tests) else None
        problem = failure_digest(report, tests, source, report_room)
    else:
        # keep the end of long logs: that's where the failures and the summary are
        problem = report if len(report) <= report_room else "...\n" + report[-report_room:]
    test_rule = (
        f"For each failing test, first decide whether the code or the test is wrong. If the failure output shows "
        f"the expected content is already on the page (e.g. a regex tripping over tags like <strong> or over line "
        f"breaks), or the test demands something the spec does not, fix the test in {stack.feature_test_path} "
        f"(an EDIT block on the test is enough) instead of the code. Never add duplicate or hidden content just "
        f"to satisfy a test, and never weaken a correct test.\nTests use {HTMLUTIL_PATH}:\n{HTMLUTIL_API}"
        if allow_test_edits
        else "Do not modify any tests."
    )
    tail = (
        f"Read-only files (cannot be changed, adapt your code to them): {sorted(stack.protected)}\n"
        f"{test_rule}\nFor a file shown with omitted lines, use EDIT blocks on the lines you can see: never output it "
        "complete unless you rewrite it entirely on purpose."
    )
    fixed = len(system) + len(brief) + len(problem) + len(tail) + 300
    snapshot = ctx.workspace.snapshot(
        _fix_context(ctx, stack, problem, allow_test_edits),
        max_chars=settings.context_chars(out_tokens, fixed_chars=fixed),
        keep_ends=True,
    )
    user = f"Product specification:\n{brief}\n\nCurrent code:\n{snapshot}\n\nProblem ({reason}):\n{problem}\n\n{tail}"
    changed: list[str] = []
    for _attempt in range(2):
        out = await ctx.llm.complete(system, user, agent="developer", max_tokens=out_tokens)
        changed = _write_allowed(ctx, stack, parse_files(out), allow_tests=allow_test_edits)
        missed = _apply_edit_blocks(ctx, stack, parse_edits(out), changed, allow_tests=allow_test_edits)
        if changed or not missed:
            break
        user += (
            "\n\nNone of your EDIT blocks could be applied: " + "; ".join(missed) + ". Copy the SEARCH lines exactly "
            "from the current code above, or output the complete file."
        )
    if missed:
        await ctx.emit("agent.warning", "developer", "Some edits did not match the code: " + "; ".join(missed), None)
    await ctx.emit(
        "agent.completed",
        "developer",
        f"Changed {len(changed)} file(s)" if changed else "No applicable changes produced",
        {"files": changed},
    )
    return changed


def _apply_edit_blocks(
    ctx: AgentContext, stack: Stack, edits: dict[str, list[tuple[str, str]]], changed: list[str], *, allow_tests: bool
) -> list[str]:
    """Apply EDIT blocks to the workspace (adding to `changed`); returns what could not be applied."""
    missed = []
    for path, pairs in edits.items():
        norm = stack.normalize(path)
        if not norm or not stack.is_writable(norm, allow_tests=allow_tests) or not ctx.workspace.exists(norm):
            missed.append(f"{path} (not an editable file)")
            continue
        before = ctx.workspace.read(norm)
        after, failed = apply_edits(before, pairs)
        if failed:
            missed.append(f"{norm} ({failed} of {len(pairs)} edits did not match)")
        if after != before and len(after.encode()) <= stack.max_file_bytes:
            ctx.workspace.write(norm, after)
            if norm not in changed:
                changed.append(norm)
    return missed
