"""Security agent: deterministic static analysis of generated code.

Rules are intentionally conservative and explainable. High-severity findings block
the pipeline and are sent back to the developer agent to fix.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.pipeline.models import Finding, SecurityReport
from app.pipeline.workspace import Workspace
from app.stacks.base import Stack


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    pattern: re.Pattern[str]
    extensions: tuple[str, ...]
    message: str


def _r(id: str, sev: str, rx: str, exts: tuple[str, ...], msg: str, flags: int = re.I) -> Rule:
    return Rule(id, sev, re.compile(rx, flags), exts, msg)


ALL = (".py", ".html", ".js", ".css", ".json", ".txt", ".md", ".svg")
RULES: list[Rule] = [
    # secrets
    _r("secret.aws-key", "high", r"AKIA[0-9A-Z]{16}", ALL, "Hard-coded AWS access key"),
    _r("secret.private-key", "high", r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----", ALL, "Private key in source"),
    _r(
        "secret.assignment",
        "high",
        r"""(api[_-]?key|secret[_-]?key|password|passwd|auth[_-]?token)\s*[:=]\s*["'][A-Za-z0-9_\-/+=]{12,}["']""",
        (".py", ".js", ".json"),
        "Hard-coded credential; read it from an environment variable",
    ),
    # python
    _r("py.eval", "high", r"(?<![\w.])(eval|exec)\s*\(", (".py",), "eval/exec on dynamic input enables code injection"),
    _r("py.shell", "high", r"subprocess\.\w+\([^)]*shell\s*=\s*True|os\.system\s*\(", (".py",), "Shell execution is not allowed in generated apps"),
    _r("py.pickle", "high", r"pickle\.loads?\s*\(", (".py",), "Unpickling data enables code execution"),
    _r("py.sql-fstring", "high", r"""\.execute(many|script)?\s*\(\s*f["']""", (".py",), "SQL built with an f-string (SQL injection); use ? placeholders"),
    _r("py.sql-format", "high", r"""\.execute\s*\(\s*["'][^"']*["']\s*(%|\.format\()""", (".py",), "SQL built with string formatting (SQL injection); use ? placeholders"),
    _r("py.debug", "medium", r"debug\s*=\s*True", (".py",), "Debug mode must be off in production"),
    _r("py.cors-any", "medium", r"allow_origins\s*=\s*\[\s*[\"']\*[\"']", (".py",), "CORS allows any origin"),
    _r("tpl.safe-filter", "high", r"\|\s*safe\b", (".html",), "Jinja |safe disables escaping (XSS risk)"),
    # browser
    _r("node.sql-template", "high", r"\.(prepare|exec)\s*\(\s*`[^`]*\$\{", (".js",), "SQL built with a template string (SQL injection); use ? placeholders"),
    _r("node.sql-concat", "high", r"""\.(prepare|exec)\s*\(\s*["'][^"']*["']\s*\+""", (".js",), "SQL built with + (SQL injection); use ? placeholders"),
    _r("node.child-process", "high", r"""require\(\s*["'](node:)?child_process["']\s*\)""", (".js",), "Running shell commands is not allowed in generated apps"),
    _r("node.cors-any", "medium", r"""Access-Control-Allow-Origin["']\s*,\s*["']\*""", (".js",), "CORS allows any origin"),
    _r("js.eval", "high", r"(?<![\w.])(eval\s*\(|new\s+Function\s*\()", (".js", ".html"), "eval/new Function in browser code"),
    _r("js.document-write", "medium", r"document\.write\s*\(", (".js", ".html"), "document.write is unsafe and slow"),
    _r("js.inner-html", "medium", r"\.innerHTML\s*=(?!=)", (".js",), "innerHTML with dynamic data can cause XSS; prefer textContent or createElement"),
    _r("html.inline-script", "high", r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", (".html",), "Inline <script> is blocked by the Content-Security-Policy; move it to a .js file"),
    _r("html.inline-handler", "high", r"\son(click|load|error|submit|change|input|mouseover)\s*=", (".html",), "Inline event handlers are blocked by the Content-Security-Policy"),
    _r("html.insecure-resource", "medium", r"""(src|href)\s*=\s*["']http://(?!localhost|127\.0\.0\.1)""", (".html", ".css"), "Insecure http:// resource (mixed content)"),
]


def scan(ws: Workspace, stack: Stack) -> SecurityReport:
    findings: list[Finding] = []
    for rel in ws.files():
        if rel in stack.protected or rel.startswith("tests/"):
            continue
        ext = "." + rel.rsplit(".", 1)[-1] if "." in rel else ""
        try:
            text = ws.read(rel)
        except UnicodeDecodeError:
            continue
        for rule in RULES:
            if ext not in rule.extensions:
                continue
            for m in rule.pattern.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                findings.append(
                    Finding(severity=rule.severity, rule=rule.id, file=rel, line=line, message=rule.message)  # type: ignore[arg-type]
                )
    return SecurityReport(findings=findings)
