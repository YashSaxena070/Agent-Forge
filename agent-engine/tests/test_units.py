
import asyncio
import re

import pytest

from app.agents import security
from app.agents.architect import enforce
from app.core.config import Settings
from app.llm.client import FakeLLM, LLMError, complete_json, extract_json, parse_files
from app.pipeline.models import ArchitecturePlan, ProductSpec, ReviewReport
from app.pipeline.workspace import Workspace, WorkspaceError
from app.sandbox.runner import SandboxRunner, summarize
from app.stacks.base import get_stack
from tests.fakes import PLAN, SPEC


def test_parse_files_handles_fences_and_multiple_blocks():
    text = (
        "Sure!\n=== FILE: site/a.html ===\n```html\n<p>a</p>\n```\n=== END FILE ===\n"
        "=== FILE: ./site/b.css ===\nbody{}\n=== END FILE ===\n"
    )
    files = parse_files(text)
    assert files == {"site/a.html": "<p>a</p>\n", "site/b.css": "body{}\n"}


def test_extract_json_from_prose_and_fences():
    assert extract_json('blah {"a": {"b": "}"}} tail') == {"a": {"b": "}"}}
    assert extract_json('```json\n{"x": 1}\n```') == {"x": 1}
    with pytest.raises(LLMError):
        extract_json("no json here")


async def test_complete_json_feeds_back_validation_errors():
    answers = iter(['{"score": 99, "approved": true}', '{"score": 7, "approved": true}'])
    llm = FakeLLM(lambda a, s, u: next(answers))
    report = await complete_json(llm, "sys", "user", ReviewReport, agent="reviewer")
    assert report.score == 7
    assert "invalid" in llm.calls[1][1]


def test_workspace_blocks_traversal(tmp_path):
    ws = Workspace(tmp_path / "w")
    ws.write("site/index.html", "x")
    assert ws.files() == ["site/index.html"]
    for bad in ("../x", "/etc/passwd", "site/../../x"):
        with pytest.raises(WorkspaceError):
            ws.write(bad, "x")


def test_stack_write_permissions():
    static = get_stack("static")
    assert static.is_writable("site/menu.html")
    assert not static.is_writable("Dockerfile")
    assert not static.is_writable("tests/test_site.py")
    assert not static.is_writable("site/../Dockerfile")
    assert not static.is_writable(".env")
    assert static.is_writable("tests/test_features.py", allow_tests=True)
    fa = get_stack("fastapi")
    assert fa.is_writable("app/main.py") and not fa.is_writable("app/security.py")


def test_architect_enforce_drops_bad_paths_and_adds_pages():
    spec = ProductSpec.model_validate(SPEC)
    plan = ArchitecturePlan.model_validate({"files": PLAN["files"][:3]})  # no menu/contact pages listed
    fixed = enforce(plan, spec, get_stack("static"), max_files=20)
    paths = [f.path for f in fixed.files]
    assert "site/menu.html" in paths and "site/contact.html" in paths
    assert paths[0].endswith(".css")


def test_spec_normalisation():
    spec = ProductSpec.model_validate({**SPEC, "slug": "Leaf & Kettle!!", "pages": [{"name": "M", "path": "menu.html", "purpose": "x"}]})
    assert spec.slug == "leaf-kettle"
    assert spec.pages[0].path == "/menu"


def test_security_scanner(tmp_path):
    ws = Workspace(tmp_path / "w")
    ws.write("app/main.py", 'conn.execute(f"SELECT * FROM t WHERE id={x}")\nAPI_KEY = "sk_live_abcdefghijklmnop"\n')
    ws.write("app/templates/x.html", "<p>{{ msg|safe }}</p><script>alert(1)</script>")
    ws.write("app/static/js/main.js", "el.innerHTML = data;")
    rules = {f.rule for f in security.scan(ws, get_stack("fastapi")).findings}
    assert {"py.sql-fstring", "secret.assignment", "tpl.safe-filter", "html.inline-script", "js.inner-html"} <= rules
    clean = Workspace(tmp_path / "c")
    clean.write("app/main.py", 'conn.execute("SELECT * FROM t WHERE id = ?", (x,))\n')
    clean.write("app/templates/x.html", '<script src="/static/js/main.js"></script>')
    assert security.scan(clean, get_stack("fastapi")).findings == []


@pytest.mark.parametrize(
    "output,code,expected",
    [
        ("Ran 9 tests in 0.01s\n\nOK", 0, (9, 0)),
        ("Ran 9 tests in 0.01s\n\nFAILED (failures=2, errors=1)", 1, (9, 3)),
        ("3 failed, 9 passed in 0.52s", 1, (12, 3)),
        ("ImportError while importing test module", 2, (1, 1)),
    ],
)
def test_summarize(output, code, expected):
    assert summarize(output, code) == expected


async def test_fastapi_scaffold_with_minimal_app_passes_baseline(tmp_path):
    """The fastapi template + a tiny correct main.py must pass its own baseline tests."""
    pytest.importorskip("jinja2")
    stack = get_stack("fastapi")
    spec = ProductSpec.model_validate({**SPEC, "stack": "fastapi", "pages": [{"name": "Home", "path": "/", "purpose": "x"}]})
    ws = Workspace(tmp_path / "w")
    for path, content in stack.scaffold(spec).items():
        ws.write(path, content)
    ws.write("app/templates/index.html", "<!doctype html><html lang='en'><head><title>Hi</title></head><body>hi</body></html>")
    ws.write("app/static/css/styles.css", "body{}")
    ws.write(
        "app/main.py",
        """from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.security import install_security

BASE = Path(__file__).parent
app = FastAPI()
install_security(app)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(request, "index.html", {})
""",
    )
    runner = SandboxRunner(Settings(sandbox_mode="subprocess", env="test"))
    report = await runner.run_tests(ws, stack, "unit")
    assert report.passed, report.output
    assert report.total == 4


def _load_htmlutil(root):
    import importlib.util

    from app.stacks.test_helpers import HTMLUTIL, HTMLUTIL_PATH

    path = root / HTMLUTIL_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HTMLUTIL, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("htmlutil_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_htmlutil_ignores_markup_that_broke_regex_tests(tmp_path):
    # Both pages are cut down from a real run whose regex feature tests failed on correct HTML.
    site = tmp_path / "site"
    site.mkdir()
    (site / "contact.html").write_text(
        "<html><body><main><section id='contact'>\n"
        "<p><strong>Address:</strong> 123 Via Roma, Florence</p>\n"
        "<p><strong>Phone:</strong> <a href='tel:+390555123456'>+39 055 512 3456</a></p>\n"
        "<form><input name='email' type='email'><textarea name='message'></textarea></form>\n"
        "</section></main>\n<footer style='x'>\n  <p>&copy; Italian Café</p>\n"
        "  <div class='social'>\n    <a href='https://instagram.com' aria-label='Instagram'><img src='/i.svg' alt=''></a>\n"
        "  </div>\n</footer><script>var hidden = 'secret';</script></body></html>",
        encoding="utf-8",
    )
    (site / "index.html").write_text("<html><body><nav><a href='/contact'>Contact</a></nav></body></html>", encoding="utf-8")
    (site / "404.html").write_text("<html><body>404</body></html>", encoding="utf-8")
    h = _load_htmlutil(tmp_path)

    page = h.load("/contact")
    assert page.has_text("address:", "123 via roma")
    assert page.has_text("address: 123 Via Roma")  # tags and whitespace between label and value don't matter
    assert page.has_text("italian cafe", within="footer")  # accent-insensitive
    assert page.has_link("instagram.com", within="footer")
    assert page.has_link("instagram.com", within=".social")
    assert not page.has_link("instagram.com", within="main")
    with pytest.raises(AssertionError, match="nothing matches 'nav'"):  # a guessed scope fails loudly
        page.has_link("instagram.com", within="nav")
    assert not page.has_text("secret")  # script contents aren't visible text
    assert page.count("input", within="form") == 1 and page.count("textarea", within="#contact") == 1
    assert "via roma" in page and repr(page) == "<Page /contact>"
    assert h.pages() == ["/", "/contact"]  # generated 404 page excluded
    assert h.load("/").links(within="nav") == ["/contact"]


def test_htmlutil_is_scaffolded_and_protected():
    from app.stacks.test_helpers import HTMLUTIL_PATH

    for name in ("static", "fastapi"):
        stack = get_stack(name)
        assert HTMLUTIL_PATH in stack.scaffold(ProductSpec(**SPEC))
        assert HTMLUTIL_PATH in stack.protected
        assert not stack.is_writable(HTMLUTIL_PATH, allow_tests=True)


def test_failing_tests_reads_unittest_and_pytest_output():
    from app.pipeline.graph import failing_tests

    unittest_out = (
        "FAIL: test_menu (tests.test_features.FeatureTests.test_menu)\n----\n"
        "ERROR: test_home (tests.test_features.FeatureTests.test_home)\nRan 5 tests\nFAILED (failures=1, errors=1)\n"
    )
    assert failing_tests(unittest_out) == [
        "test_home (tests.test_features.FeatureTests.test_home)",
        "test_menu (tests.test_features.FeatureTests.test_menu)",
    ]
    assert failing_tests("FAILED tests/test_features.py::test_form_rejects_empty - AssertionError: x\n") == [
        "test_form_rejects_empty"
    ]
    assert failing_tests("") == [] and failing_tests("5 passed") == []


def test_htmlutil_reads_link_texts_meta_and_images(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text(
        "<html><head><meta name='viewport' content='width=device-width'>"
        "<meta property='og:title' content='Cafe'><style>.x{color:red}</style></head><body>"
        "<nav><a href='/'>Home</a> <a href='/menu.html'><span>Our</span>\n <b>Menu</b></a>"
        "<a href='https://instagram.com/x' aria-label='Instagram'><img src='/ig.svg' alt=''></a></nav>"
        "<main><img src='/img/hero.jpg' alt='Fresh espresso'><img alt='no src'></main></body></html>",
        encoding="utf-8",
    )
    page = _load_htmlutil(tmp_path).load("/")
    assert page.link_texts(within="nav") == ["Home", "Our Menu", "Instagram"]
    assert page.has_link("our menu", within="nav") and page.has_link("/menu") and page.has_link("Instagram")
    assert not page.has_link("contact")
    assert page.meta("viewport") == "width=device-width" and page.meta("og:title") == "Cafe"
    assert page.meta("description") is None
    assert page.images(within="main") == ["/img/hero.jpg"]
    assert page.has_image("hero") and page.has_image("espresso") and page.has_image()
    assert not page.has_image("logo") and not page.has_text("color:red")


SPLICE_SOURCE = '''import unittest
from htmlutil import load


class SiteTests(unittest.TestCase):
    def test_keeps_passing(self):
        self.assertTrue(load("/").has_text("tea"))

    def test_menu_count(self):
        self.assertEqual(load("/menu").count("li", within="#teas"), 6)

    @unittest.skipIf(False, "never")
    def test_phone(self):
        self.assertTrue(False)

    def test_colours(self):
        self.assertTrue(False)


class FooterTests(unittest.TestCase):
    def test_only_one(self):
        self.assertTrue(False)
'''


def test_splice_tests_replaces_and_removes_only_failing_tests():
    from app.agents.tester import failed_test_names, splice_tests

    report = (
        "test_menu_count (test_features.SiteTests.test_menu_count) ... FAIL\n"
        "======================================================================\n"
        "FAIL: test_menu_count (test_features.SiteTests.test_menu_count)\n"
        "ERROR: test_phone (test_features.SiteTests.test_phone)\n"
        "FAIL: test_colours (test_features.SiteTests.test_colours)\n"
        "FAIL: test_only_one (test_features.FooterTests.test_only_one)\n"
    )
    failing = failed_test_names(report)
    assert failing == {"test_menu_count", "test_phone", "test_colours", "test_only_one"}
    assert failed_test_names("FAILED tests/test_features.py::TestX::test_y - assert 0") == {"test_y"}
    answer = (
        "Here you go:\n```python\nimport re\nfrom htmlutil import load\n\n"
        "def test_menu_count(self):\n"
        '    self.assertEqual(load("/menu").count("li", within="section.menu ul"), 9)\n\n'
        "def test_phone(self):\n"
        '    self.assertTrue(re.search(r"\\+91", load("/contact").text()))\n\n'
        "def test_keeps_passing(self):\n    self.fail('QA must not touch passing tests')\n\n"
        "# REMOVE test_colours\n# REMOVE test_only_one\n```"
    )
    out, changed, removed = splice_tests(SPLICE_SOURCE, answer, failing)
    compile(out, "test_features.py", "exec")
    assert changed == ["test_menu_count", "test_phone"] and removed == ["test_colours", "test_only_one"]
    assert 'within="section.menu ul"), 9)' in out and "#teas" not in out
    assert "    def test_phone(self):\n        self.assertTrue(re.search" in out  # re-indented into the class
    assert "skipIf" not in out  # the old decorator went with the old method
    assert "QA must not touch" not in out and 'has_text("tea")' in out
    assert "test_colours" not in out and "test_only_one" not in out
    assert "class FooterTests(unittest.TestCase):\n    pass" in out  # an emptied class stays valid
    assert out.startswith("import unittest\nfrom htmlutil import load\nimport re\n")  # needed import added once
    # an answer that changes nothing leaves the file alone
    assert splice_tests(SPLICE_SOURCE, "All tests are right.", failing) == (SPLICE_SOURCE, [], [])


def test_htmlutil_selectors_scopes_and_outline(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text(
        "<html><head><title>Leaf &amp; Kettle</title></head><body>"
        "<header><nav><a href='/'>Home</a><a href='/menu' class='active'>Menu</a></nav></header>"
        "<main><section class='hero dark' id='top'><h1>Fresh tea</h1>"
        "<svg><title>decorative</title></svg><img src='/img/hero.jpg' alt='Cup'></section>"
        "<section class='menu'><h2>Teas</h2><ul><li>Masala Chai - &#8377;120</li><li>Sencha - &#8377;150</li></ul>"
        "<form action='/subscribe' method='post'><input name='email' type='email' required></form></section></main>"
        "<footer><p>&copy; 2026</p><div class='social'><a href='tel:+919876543210'>Call</a></div></footer>"
        "</body></html>",
        encoding="utf-8",
    )
    h = _load_htmlutil(tmp_path)
    page = h.load("/")
    assert page.title == "Leaf & Kettle"  # an inline SVG's <title> is not the page title
    assert page.has_text("fresh tea", within="section.hero") and page.has_text("tea", within="#top.dark")
    assert page.count("li", within="section.menu ul") == 2 and page.count("main li") == 2
    assert page.texts("li", within=".menu") == ["Masala Chai - ₹120", "Sencha - ₹150"]
    assert page.texts("nav a.active") == ["Menu"]
    assert page.has_link("tel:", within="footer .social") and page.count('a[href^="tel:"]') == 1
    assert page.elements("input[type=email]", within="form")[0]["name"] == "email"
    assert page.count("[required]") == 1 and page.count("a[href$=menu]") == 1 and page.count("a[href*=enu]") == 1
    assert page.count("section:not(.menu)") == 1 and page.count("a:not([href^='tel:'])") == 2
    assert page.texts("li", within="section:not(.hero) ul") == page.texts("ul > li")  # '>' read as descendant
    assert page.count(":not(section)", within="main") > 0
    img = page.images(within="main")[0]
    assert img == "/img/hero.jpg" and img.alt == "Cup" and img.get("alt") == "Cup" and img["alt"] == "Cup"
    assert "hero" in img and img[:4] == "/img"
    with pytest.raises(AssertionError, match=r"nothing matches '#teas'.*section#top\.hero\.dark"):
        page.count("li", within="#teas")
    with pytest.raises(ValueError, match="unsupported selector"):
        page.count("li:first-child")
    outline = page.outline()
    for part in (
        'header\n  nav\n    a "Home" -> /',
        "  section#top.hero.dark\n    h1 \"Fresh tea\"\n    img src=/img/hero.jpg alt='Cup'",
        '    ul (2 items) "Masala Chai - ₹120"; "Sencha - ₹150"',
        "    form action='/subscribe' method=post\n      input name='email' type='email' required",
        '  div.social\n    a "Call" -> tel:+919876543210',
    ):
        assert part in outline, outline
    assert "decorative" not in outline


def test_static_stack_outline_for_qa(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<html><head><title>Home</title></head><body><h1>Hi</h1></body></html>", "utf-8")
    (site / "menu.html").write_text("<html><body><ul><li>A</li></ul></body></html>", "utf-8")
    (site / "404.html").write_text("<html><body>404</body></html>", "utf-8")
    text = get_stack("static").page_outline(tmp_path, 4000)
    assert text.index("load('/')") < text.index("load('/menu')") and "404" not in text
    assert 'h1 "Hi"' in text and 'ul (1 items) "A"' in text
    assert get_stack("fastapi").page_outline(tmp_path, 4000) == ""


def test_edit_blocks_parse_and_apply_tolerantly():
    from app.llm.client import apply_edits, parse_edits

    out = (
        "Fixing the footer.\n=== EDIT: ./site/menu.html ===\n<<<<<<< SEARCH\n"
        "<p>Leaf &amp; Kettle © 2024</p>\n=======\n<p>&copy; 2024 Leaf &amp; Kettle Tea Café</p>\n>>>>>>> REPLACE\n"
        "<<<<<<< SEARCH\n    <h1>Menu</h1>\n=======\n    <h1>Our Menu</h1>\n>>>>>>> REPLACE\n=== END EDIT ===\n"
        "=== EDIT: site/x.html ===\n<<<<<<< SEARCH\nnot there\n=======\nnew\n>>>>>>> REPLACE\n=== END EDIT ===\n"
    )
    edits = parse_edits(out)
    assert list(edits) == ["site/menu.html", "site/x.html"] and len(edits["site/menu.html"]) == 2
    page = "<main>\n  <h1>Menu</h1>\n</main>\n<footer>\n        <p>Leaf &amp; Kettle © 2024</p>\n</footer>\n"
    new, failed = apply_edits(page, edits["site/menu.html"])
    assert failed == 0
    assert "<p>&copy; 2024 Leaf &amp; Kettle Tea Café</p>\n</footer>" in new  # matched despite the indentation
    assert "<h1>Our Menu</h1>" in new and "<h1>Menu</h1>" not in new
    assert apply_edits(page, edits["site/x.html"]) == (page, 1)
    twice = "<p>a</p>\n<p>a</p>\n"
    assert apply_edits(twice, [("<p>a</p>\n", "<p>b</p>\n")]) == (twice, 1)  # ambiguous: refused


def test_failure_digest_shows_failing_tests_not_the_passing_list():
    from app.agents.testreport import failure_digest

    source = SPLICE_SOURCE
    report = (
        "".join(f"test_ok_{i} (test_site.T.test_ok_{i}) ... ok\n" for i in range(40))
        + "test_menu_count (test_features.SiteTests.test_menu_count) ... FAIL\n\n"
        "======================================================================\n"
        "FAIL: test_menu_count (test_features.SiteTests.test_menu_count)\n"
        "----------------------------------------------------------------------\n"
        "AssertionError: 9 != 6\n\n----------------------------------------------------------------------\n"
        "Ran 41 tests in 0.05s\n\nFAILED (failures=1)\n"
    )
    digest = failure_digest(report, "tests/test_features.py", source, 3000)
    assert digest.startswith("Test run: Ran 41 tests in 0.05s FAILED (failures=1)")
    assert 'count("li", within="#teas"), 6)' in digest and "def test_keeps_passing" not in digest
    assert "AssertionError: 9 != 6" in digest and "test_ok_3" not in digest
    assert "Failing tests" not in failure_digest(report, "tests/test_features.py", None, 3000)


def test_snapshot_can_keep_the_end_of_a_long_file(tmp_path):
    ws = Workspace(tmp_path)
    body = "".join(f"<p>line {i}</p>\n" for i in range(400)) + "<footer>Leaf &amp; Kettle</footer>\n"
    ws.write("site/menu.html", body)
    cut = ws.snapshot(["site/menu.html"], max_chars=2000, keep_ends=True)
    assert "<p>line 0</p>" in cut and "<footer>Leaf &amp; Kettle</footer>" in cut and "lines omitted" in cut
    assert len(cut) <= 2000
    assert "<footer>" not in ws.snapshot(["site/menu.html"], max_chars=2000)  # default keeps the start only


async def test_developer_fixes_a_long_page_with_an_edit_block(tmp_path):
    from app.agents import developer
    from app.agents.base import AgentContext

    ws = Workspace(tmp_path / "w")
    stack = get_stack("static")
    page = "<html><body>\n" + "".join(f"<p>item {i}</p>\n" for i in range(300)) + "<footer><p>Leaf</p></footer>\n</body></html>\n"
    ws.write("site/menu.html", page)
    ws.write(stack.feature_test_path, SPLICE_SOURCE)
    prompts: list[str] = []
    answers = iter(
        [
            "=== EDIT: site/menu.html ===\n<<<<<<< SEARCH\n<p>Missing</p>\n=======\nx\n>>>>>>> REPLACE\n=== END EDIT ===",
            "=== EDIT: site/menu.html ===\n<<<<<<< SEARCH\n<footer><p>Leaf</p></footer>\n=======\n"
            "<footer><p>Leaf &amp; Kettle Tea Cafe</p></footer>\n>>>>>>> REPLACE\n=== END EDIT ===",
        ]
    )

    def team(agent, system, user):
        prompts.append(user)
        return next(answers)

    events = []

    async def emit(*args):
        events.append(args)

    s = Settings(env="test", llm_provider="groq", llm_api_key="x", auth_disabled=True, workspace_dir=tmp_path)
    ctx = AgentContext("r", s, FakeLLM(team), emit, ws)
    report = "FAIL: test_only_one (test_features.FooterTests.test_only_one)\nAssertionError: footer lacks cafe name\n"
    changed = await developer.fix(ctx, ProductSpec(**SPEC), stack, reason="failing tests", report=report, allow_test_edits=True)
    assert changed == ["site/menu.html"]
    assert "<footer><p>Leaf &amp; Kettle Tea Cafe</p></footer>" in ws.read("site/menu.html")
    assert len(prompts) == 2 and "None of your EDIT blocks could be applied" in prompts[1]
    first = prompts[0]
    assert "<footer><p>Leaf</p></footer>" in first and "lines omitted" in first  # the end of the page is visible
    assert "def test_only_one" in first and "page.has_text(" in first  # failing test + helper API, not its source
    assert "def _compile" not in first


def _site_plan(pages: int):
    files = [{"path": "site/css/styles.css", "purpose": "styles"}, {"path": "site/js/main.js", "purpose": "nav"}]
    files += [{"path": f"site/p{i}.html", "purpose": f"page {i}"} for i in range(pages)]
    files.append({"path": "site/images/logo.svg", "purpose": "logo"})
    return ArchitecturePlan(files=files, notes="")


class _PageWriter:
    """Fake developer that records how many calls run at the same time."""

    def __init__(self, fail_on: str | None = None) -> None:
        self.active = self.peak = 0
        self.order: list[str] = []
        self.saw_css: dict[str, bool] = {}
        self.fail_on = fail_on
        self.finished: list[str] = []

    async def __call__(self, agent, system, user):
        target = re.search(r"Now write these files: (.+)$", user, re.M).group(1).split(", ")[0]
        self.order.append(target)
        self.saw_css[target] = ".brand{color:green}" in user
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await asyncio.sleep(0.05)
            if target == self.fail_on:
                raise LLMError(f"developer: could not write {target}")
            await asyncio.sleep(0.05)
        finally:
            self.active -= 1
        self.finished.append(target)
        body = ".brand{color:green}\n" if target.endswith(".css") else f"<!-- {target} -->\n"
        return f"=== FILE: {target} ===\n{body}=== END FILE ===\n"


def _dev_ctx(tmp_path, writer, **settings):
    from app.agents.base import AgentContext

    async def emit(*_):
        return None

    s = Settings(env="test", auth_disabled=True, llm_provider="fake", workspace_dir=tmp_path, **settings)
    return AgentContext("r", s, FakeLLM(writer), emit, Workspace(tmp_path / "w"))


async def test_developer_writes_pages_in_parallel_after_the_shared_files(tmp_path):
    from app.agents import developer

    writer = _PageWriter()
    ctx = _dev_ctx(tmp_path, writer, llm_parallel_calls=3)
    written = await developer.implement(ctx, ProductSpec(**SPEC), _site_plan(6), get_stack("static"))
    assert len(written) == 9 and all(ctx.workspace.exists(p) for p in written)
    assert writer.order[:2] == ["site/css/styles.css", "site/js/main.js"]  # shared files first, in order
    assert writer.peak == 3  # pages and images run three at a time
    pages = [t for t in writer.order if t.endswith((".html", ".svg"))]
    assert len(pages) == 7 and all(writer.saw_css[p] for p in pages)  # every page saw the finished stylesheet


async def test_developer_stays_sequential_by_default(tmp_path):
    from app.agents import developer

    writer = _PageWriter()
    ctx = _dev_ctx(tmp_path, writer)
    assert ctx.settings.llm_parallel_calls == 1
    await developer.implement(ctx, ProductSpec(**SPEC), _site_plan(3), get_stack("static"))
    assert writer.peak == 1
    assert Settings(env="test", auth_disabled=True, llm_provider="nvidia").llm_parallel_calls == 4


async def test_a_failing_page_stops_the_others_and_reports_a_plain_error(tmp_path):
    from app.agents import developer

    writer = _PageWriter(fail_on="site/p1.html")
    ctx = _dev_ctx(tmp_path, writer, llm_parallel_calls=4)
    with pytest.raises(LLMError, match="could not write site/p1.html"):
        await developer.implement(ctx, ProductSpec(**SPEC), _site_plan(6), get_stack("static"))
    assert writer.active == 0  # nothing left running in the background
    assert "site/p5.html" not in writer.finished  # pages still in flight were cancelled


def test_node_stack_scaffold_paths_and_permissions(tmp_path):
    from app.stacks.test_helpers import HTMLUTIL_PATH

    node = get_stack("node")
    spec = ProductSpec.model_validate({**SPEC, "stack": "node"})
    files = node.scaffold(spec)
    for f in ("Dockerfile", "package.json", "server.js", "src/security.js", "src/db.js", "tests/conftest.py",
              "tests/test_smoke.py", HTMLUTIL_PATH):
        assert f in files, f
        assert f in node.protected and not node.is_writable(f, allow_tests=True), f
    assert '"express": "4.21.2"' in files["package.json"]
    assert "USER node" in files["Dockerfile"] and node.container_port == 3000 and node.data_volume
    for ok in ("src/app.js", "src/routes/orders.js", "public/index.html", "public/css/styles.css", "public/js/main.js"):
        assert node.is_writable(ok), ok
    for bad in ("src/security.js", "src/db.js", "server.js", "node_modules/x.js", "public/../server.js", "src/a/b/c.js"):
        assert not node.is_writable(bad), bad
    assert node.page_file("/") == "public/index.html" and node.page_file("/menu") == "public/menu.html"
    assert node.is_writable("tests/test_features.py", allow_tests=True)


def test_node_stack_outline_architect_and_security(tmp_path):
    node = get_stack("node")
    spec = ProductSpec.model_validate({**SPEC, "stack": "node"})
    (tmp_path / "public").mkdir()
    (tmp_path / "public" / "index.html").write_text(
        "<html><head><title>Home</title></head><body><nav><a href='/menu'>Menu</a></nav><h1>Hi</h1></body></html>",
        encoding="utf-8",
    )
    outline = node.page_outline(tmp_path, 4000)
    assert "client.get" in outline and "Home" in outline and "Menu" in outline

    plan = ArchitecturePlan.model_validate({"files": [{"path": "app/main.py", "purpose": "x"}]})
    paths = [f.path for f in enforce(plan, spec, node, max_files=20).files]
    assert "app/main.py" not in paths
    assert paths[0] == "public/css/styles.css"
    assert paths.index("src/app.js") < paths.index("public/js/main.js") < paths.index("public/index.html")

    ws = Workspace(tmp_path / "w")
    ws.write("src/app.js", "db.prepare(`SELECT * FROM t WHERE id=${id}`);\nrequire('child_process');\n"
             "db.exec('DELETE FROM t WHERE id=' + id);\nres.set('Access-Control-Allow-Origin', '*');\n")
    rules = {f.rule for f in security.scan(ws, node).findings}
    assert {"node.sql-template", "node.sql-concat", "node.child-process", "node.cors-any"} <= rules
    clean = Workspace(tmp_path / "c")
    clean.write("src/app.js", "db.prepare('SELECT * FROM t WHERE id = ?').get(id);\n")
    assert security.scan(clean, node).findings == []


def test_hosted_postgres_url_gets_its_own_engine_database():
    from app.store.dburl import resolve

    neon = "postgresql://neondb_owner:p%40ss@ep-x-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    db = resolve(neon)
    assert db.sqlalchemy_url == "postgresql+asyncpg://neondb_owner:p%40ss@ep-x-pooler.us-east-2.aws.neon.tech/agentforge_engine?ssl=require"
    assert db.libpq_url == neon.replace("/neondb?", "/agentforge_engine?")  # psycopg keeps every libpq option
    assert db.admin_url == neon and db.name == "agentforge_engine"
    assert resolve("postgres://u:p@h:5432/app").sqlalchemy_url == "postgresql+asyncpg://u:p@h:5432/agentforge_engine"

    explicit = resolve("postgresql+asyncpg://u:p@postgres:5432/agentforge_engine")
    assert explicit.sqlalchemy_url.endswith("@postgres:5432/agentforge_engine") and explicit.admin_url is None
    assert explicit.libpq_url == "postgresql://u:p@postgres:5432/agentforge_engine"
    assert resolve("sqlite+aiosqlite:///x.db").libpq_url is None
