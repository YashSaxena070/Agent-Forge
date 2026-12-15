"""QA agent: writes feature tests from the acceptance criteria."""

from __future__ import annotations

import ast
import re
import textwrap

from app.agents.base import TEAM_PREAMBLE, AgentContext
from app.agents.testreport import failed_test_names, failures_only, span, test_functions
from app.llm.client import FILE_FORMAT_INSTRUCTIONS, parse_files
from app.pipeline.models import ProductSpec
from app.stacks.base import Stack

SYSTEM = f"""{TEAM_PREAMBLE}

ROLE: QA Engineer.
Write automated tests that verify the acceptance criteria against the code as written.
Tests must be deterministic, need no network, and assert user-visible behaviour.
Write between 4 and 12 focused test functions.

{FILE_FORMAT_INSTRUCTIONS}"""


OUTLINE_HEAD = (
    "PAGE OUTLINE (generated from the real pages by tests/htmlutil.py: these selectors, texts and counts are exactly\n"
    "what your tests will see; use only selectors that appear here):\n"
)


def _app_files(ctx: AgentContext, stack: Stack) -> list[str]:
    # pages first: that's what feature tests read
    return sorted(
        (rel for rel in ctx.workspace.files() if stack.is_writable(rel)),
        key=lambda r: (not r.endswith((".html", "main.py")), r),
    )


def _outline(ctx: AgentContext, stack: Stack, max_chars: int) -> str:
    text = stack.page_outline(ctx.workspace.root, max_chars - len(OUTLINE_HEAD))
    return OUTLINE_HEAD + text + "\n" if text else ""


async def write_tests(ctx: AgentContext, spec: ProductSpec, stack: Stack) -> bool:
    await ctx.emit("agent.started", "qa", "Writing feature tests from acceptance criteria", None)
    system = SYSTEM + "\n\n" + stack.tester_guide()
    head = "Acceptance criteria:\n" + "\n".join(f"- {c}" for c in spec.acceptance_criteria) + "\n\n"
    out_tokens = ctx.settings.output_tokens(3500)
    budget = ctx.settings.context_chars(out_tokens, fixed_chars=len(system) + len(head) + 600)
    # the outline is what tests can rely on; raw code fills whatever room is left
    outline = _outline(ctx, stack, budget * 2 // 3)
    snapshot = ctx.workspace.snapshot(_app_files(ctx, stack), max_chars=max(600, budget - len(outline)))
    error = ""
    for _ in range(2):
        user = (
            f"{head}{outline}Application code:\n{snapshot}\n\n"
            f"Write exactly one file: {stack.feature_test_path}{error}"
        )
        out = await ctx.llm.complete(system, user, agent="qa", max_tokens=out_tokens)
        files = parse_files(out)
        body = files.get(stack.feature_test_path) or (next(iter(files.values())) if len(files) == 1 else None)
        if not body:
            error = "\n\nYour previous answer did not contain the test file in the required format."
            continue
        try:
            compile(body, stack.feature_test_path, "exec")
        except SyntaxError as exc:
            error = f"\n\nYour previous test file had a syntax error: {exc}. Return a corrected file."
            continue
        ctx.workspace.write(stack.feature_test_path, body)
        count = body.count("def test_")
        await ctx.emit("agent.completed", "qa", f"Wrote {count} feature tests", None)
        return True
    await ctx.emit("agent.warning", "qa", "Could not produce valid feature tests; baseline tests only", None)
    return False




REVIEW_SYSTEM = f"""{TEAM_PREAMBLE}

ROLE: QA Engineer.
You review automated feature tests that keep failing and correct the ones that test the wrong thing."""

REVIEW_RULES = """The tests below fail, and the developer's last fix did not change which ones fail.
Review each failing test against the acceptance criteria and the page outline:
- If the app already provides what the criteria ask for, the TEST is wrong. Typical causes: selectors that are not
  in the outline ("nothing matches ..."), looking for meta tags, CSS or attributes in the visible text, comparing link
  texts with hrefs, invented formats (phone digit counts), exact wording or counts the criteria do not state, misusing
  the helper API. Correct it using the helper API and only selectors from the outline.
- If the criterion cannot be checked from the HTML at all (colours, fonts, look and feel), remove the test.
- If the app really lacks something the criteria require, keep the test unchanged: the developer will fix the app.

Answer with ONE ```python code block that contains, for each test you change, the complete corrected test method
(same name and signature as before), plus any import lines it needs at the top of the block.
For a test to remove, write a line `# REMOVE test_name` in the block. Leave out tests you keep unchanged."""

_REMOVE = re.compile(r"#\s*REMOVE\s+(test\w*)")
_CODE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)
_functions, _span, _failures_only = test_functions, span, failures_only

def splice_tests(source: str, answer: str, failing: set[str]) -> tuple[str, list[str], list[str]]:
    """Apply QA's corrected/removed test methods to the test file. Returns (new source, changed, removed)."""
    original = ast.parse(source)
    targets = {name: node for name, node in _functions(original).items() if name in failing}
    blocks = _CODE.findall(answer) or [answer]
    code = textwrap.dedent("\n".join(blocks))
    removed = sorted({n for n in _REMOVE.findall(answer) if n in targets})
    try:
        new_tree = ast.parse(code)
    except SyntaxError:
        new_tree = ast.Module(body=[], type_ignores=[])
    new_lines = code.splitlines()
    replacements: dict[str, list[str]] = {}
    for name, node in _functions(new_tree).items():
        if name in targets and name not in removed:
            start, end = _span(node)
            replacements[name] = textwrap.dedent("\n".join(new_lines[start:end])).splitlines()
    lines = source.splitlines()
    edits = []
    for name, node in targets.items():
        start, end = _span(node)
        if name in removed:  # `pass` keeps a class valid even when all its tests go
            edits.append((start, end, [" " * node.col_offset + "pass"] if node.col_offset else []))
        elif name in replacements:
            pad = " " * node.col_offset
            edits.append((start, end, [pad + ln if ln.strip() else "" for ln in replacements[name]]))
    for start, end, repl in sorted(edits, reverse=True):
        lines[start:end] = repl
    # imports the corrected tests need
    have = {ast.unparse(n) for n in original.body if isinstance(n, ast.Import | ast.ImportFrom)}
    wanted = [ast.unparse(n) for n in new_tree.body if isinstance(n, ast.Import | ast.ImportFrom)]
    missing = [imp for imp in dict.fromkeys(wanted) if imp not in have]
    if missing:
        last_import = max(
            (n.end_lineno or n.lineno for n in original.body if isinstance(n, ast.Import | ast.ImportFrom)), default=0
        )
        lines[last_import:last_import] = missing
    return "\n".join(lines) + "\n", sorted(replacements), removed


async def review_tests(ctx: AgentContext, spec: ProductSpec, stack: Stack, report: str) -> bool:
    """QA re-examines feature tests that keep failing although the developer changed the code.

    Only the failing tests are shown and only corrected methods come back: small enough for free-tier
    request limits, and the passing tests cannot be lost on the way.
    """
    path = stack.feature_test_path
    if not ctx.workspace.exists(path):
        return False
    source = ctx.workspace.read(path)
    try:
        defined = _functions(ast.parse(source))
    except SyntaxError:
        return False  # a broken test file is the developer's to fix
    failing = failed_test_names(report) & set(defined)
    if not failing:
        return False
    await ctx.emit("agent.started", "qa", f"Reviewing {len(failing)} test(s) that keep failing", None)
    lines = source.splitlines()
    first = min(_span(node)[0] for node in defined.values())
    preamble = "\n".join(ln for ln in lines[:first] if ln.strip())
    failing_src = "\n\n".join("\n".join(lines[slice(*_span(defined[n]))]) for n in sorted(failing))

    system = REVIEW_SYSTEM + "\n\n" + stack.tester_guide()
    head = "Acceptance criteria:\n" + "\n".join(f"- {c}" for c in spec.acceptance_criteria) + "\n\n"
    out_tokens = ctx.settings.output_tokens(2000)
    room = ctx.settings.context_chars(out_tokens, fixed_chars=len(system) + len(head) + len(REVIEW_RULES) + 400)
    tests = f"{preamble}\n...\n{failing_src}"
    tests = tests if len(tests) <= room * 2 // 5 else tests[: room * 2 // 5] + "\n# ... [truncated]"
    failures = _failures_only(report, room // 5)
    outline = _outline(ctx, stack, room - len(tests) - len(failures))
    error = ""
    for _ in range(2):
        user = (
            f"{head}{outline}\nFailing tests (from {path}):\n```python\n{tests}\n```\n\n"
            f"Failure output:\n{failures}\n\n{REVIEW_RULES}{error}"
        )
        out = await ctx.llm.complete(system, user, agent="qa", max_tokens=out_tokens)
        try:
            body, changed, removed = splice_tests(source, out, failing)
            compile(body, path, "exec")
        except SyntaxError as exc:
            error = f"\n\nYour previous answer could not be applied ({exc.msg}, line {exc.lineno}). Answer again."
            continue
        if not changed and not removed:
            await ctx.emit("agent.completed", "qa", "Reviewed the failing tests: they are correct, the app must change", None)
            return False
        ctx.workspace.write(path, body)
        parts = [f"corrected {', '.join(changed)}" if changed else "", f"removed {', '.join(removed)}" if removed else ""]
        await ctx.emit(
            "agent.completed", "qa", "Revised the feature tests: " + "; ".join(p for p in parts if p), {"files": [path]}
        )
        return True
    await ctx.emit("agent.warning", "qa", "Could not revise the tests; keeping them", None)
    return False
