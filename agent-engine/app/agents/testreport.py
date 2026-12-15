"""Reading test reports: which tests failed, why, and the source of those tests.

Free-tier models get a few thousand characters of context. A raw unittest log spends most of
them listing tests that passed, so agents get a digest instead: the failing tests' code next to
the failure details.
"""

from __future__ import annotations

import ast
import re

_FAILED_NAME = re.compile(r"^(?:FAIL|ERROR): (test\w*)|^FAILED \S*::(?:\w+::)?(test\w*)", re.M)
_SUMMARY = re.compile(r"^(Ran \d+ tests? .*|FAILED \(.*\)|OK.*|=+ .*(?:passed|failed).* =+)$", re.M)

TestFunction = ast.FunctionDef | ast.AsyncFunctionDef


def failed_test_names(report: str) -> set[str]:
    """Names of failing test functions in unittest or pytest output."""
    return {m.group(1) or m.group(2) for m in _FAILED_NAME.finditer(report or "")}


def failures_only(report: str, limit: int) -> str:
    """The failure details of a test report (not the list of passing tests), within `limit` characters."""
    starts = [i for i in (report.find("\n====="), report.find("\n_____")) if i >= 0]
    text = report[min(starts) :].strip() if starts else report
    return text if len(text) <= limit else text[:limit] + "\n... [truncated]"


def test_functions(tree: ast.Module) -> dict[str, TestFunction]:
    """Test functions at module level and in classes, by name."""
    found = {}
    for node in tree.body:
        for item in node.body if isinstance(node, ast.ClassDef) else [node]:
            if isinstance(item, TestFunction) and item.name.startswith("test"):
                found[item.name] = item
    return found


def span(node: TestFunction) -> tuple[int, int]:
    """0-based [start, end) line range of a function including its decorators."""
    start = min([node.lineno] + [d.lineno for d in node.decorator_list])
    return start - 1, node.end_lineno or node.lineno


def failing_sources(report: str, source: str) -> dict[str, str]:
    """Source code of the tests in `source` that failed in `report`, by name."""
    try:
        defined = test_functions(ast.parse(source))
    except SyntaxError:
        return {}
    lines = source.splitlines()
    return {
        name: "\n".join(lines[slice(*span(defined[name]))])
        for name in sorted(failed_test_names(report) & set(defined))
    }


def failure_digest(report: str, test_path: str, test_source: str | None, limit: int) -> str:
    """Failing tests' code plus the failure details, within `limit` characters."""
    summary = " ".join(m.group(0).strip() for m in _SUMMARY.finditer(report or ""))
    sources = failing_sources(report, test_source) if test_source else {}
    code = ""
    if sources:
        body = "\n\n".join(sources.values())
        code = f"Failing tests (from {test_path}):\n{body}\n\n"
        if len(code) > limit // 2:
            code = code[: limit // 2] + "\n... [truncated]\n\n"
    head = f"Test run: {summary}\n" if summary else ""
    return head + code + "Failure details:\n" + failures_only(report, max(600, limit - len(code) - len(head)))
