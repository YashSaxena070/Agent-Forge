"""A scripted 'LLM' that builds a small tea cafe website, used to test the whole pipeline offline."""

from __future__ import annotations

import json
import re

SPEC = {
    "app_name": "Leaf & Kettle Tea Cafe",
    "slug": "leaf-and-kettle",
    "summary": "A cosy neighbourhood tea cafe website with a menu and contact details.",
    "stack": "static",
    "pages": [
        {"name": "Home", "path": "/", "purpose": "Welcome visitors", "sections": ["hero", "highlights"]},
        {"name": "Menu", "path": "/menu", "purpose": "List teas and snacks with prices", "sections": ["teas", "snacks"]},
        {"name": "Contact", "path": "/contact", "purpose": "Address, hours and phone", "sections": ["visit"]},
    ],
    "features": ["navigation", "responsive layout"],
    "entities": [],
    "style": "warm greens and cream",
    "acceptance_criteria": [
        "Home page shows the cafe name",
        "Menu lists Masala Chai with a price",
        "Contact page shows opening hours",
    ],
}

PLAN = {
    "files": [
        {"path": "site/css/styles.css", "purpose": "styles"},
        {"path": "site/js/main.js", "purpose": "mobile nav toggle"},
        {"path": "site/index.html", "purpose": "home"},
        {"path": "site/menu.html", "purpose": "menu"},
        {"path": "site/contact.html", "purpose": "contact"},
        {"path": "../../etc/passwd", "purpose": "evil path that must be dropped"},
        {"path": "Dockerfile", "purpose": "protected file that must be dropped"},
    ],
    "notes": "simple static site",
}


def page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} | Leaf &amp; Kettle</title>
  <link rel="stylesheet" href="/css/styles.css">
</head>
<body>
  <nav><a href="/">Home</a> <a href="/menu">Menu</a> <a href="/contact">Contact</a></nav>
  <main>{body}</main>
  <script src="/js/main.js"></script>
</body>
</html>
"""


FILES = {
    "site/css/styles.css": "body{font-family:system-ui;background:#fdf8ef;color:#1f3b2c}\n",
    "site/js/main.js": "document.addEventListener('DOMContentLoaded',()=>{});\n",
    "site/index.html": page("Home", "<h1>Leaf &amp; Kettle Tea Cafe</h1><p>Fresh tea daily.</p>"),
    # first version links to a page that does not exist -> baseline test fails -> fix loop
    "site/menu.html": page("Menu", "<h1>Menu</h1><ul><li>Masala Chai - $4</li></ul><a href='/specials'>Specials</a>"),
    # inline script -> passes tests, but the security agent blocks it -> fix loop
    "site/contact.html": page("Contact", "<h1>Visit us</h1><p>Open daily 8am-8pm</p><script>console.log('hi')</script>"),
}

FIXED_MENU = page("Menu", "<h1>Menu</h1><ul><li>Masala Chai - $4</li><li>Sencha - $5</li></ul>")
FIXED_CONTACT = page("Contact", "<h1>Visit us</h1><p>Open daily 8am-8pm</p><a href=\"tel:+15550100\">Call</a>")

FEATURE_TESTS = '''import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"


class FeatureTests(unittest.TestCase):
    def test_home_shows_name(self):
        self.assertIn("leaf &amp; kettle", (SITE / "index.html").read_text(encoding="utf-8").lower())

    def test_menu_lists_masala_chai(self):
        self.assertIn("masala chai", (SITE / "menu.html").read_text(encoding="utf-8").lower())

    def test_contact_shows_hours(self):
        self.assertIn("8am", (SITE / "contact.html").read_text(encoding="utf-8").lower())
'''


def block(path: str, body: str) -> str:
    return f"=== FILE: {path} ===\n{body}\n=== END FILE ===\n"


class ScriptedTeam:
    def __init__(self, review_score: int = 8) -> None:
        self.review_score = review_score
        self.fix_calls = 0

    def __call__(self, agent: str, system: str, user: str) -> str:
        if agent == "planner":
            return "Here is the spec:\n```json\n" + json.dumps(SPEC) + "\n```"
        if agent == "architect":
            return json.dumps(PLAN)
        if agent == "qa":
            return block("tests/test_features.py", FEATURE_TESTS)
        if agent == "reviewer":
            return json.dumps(
                {"score": self.review_score, "approved": self.review_score >= 7, "strengths": ["clean"], "issues": []}
            )
        if agent == "developer":
            if "Now write these files:" in user:
                targets = re.search(r"Now write these files: (.+)$", user, re.M).group(1).split(", ")
                return "".join(block(t, FILES[t]) for t in targets) + block("Dockerfile", "FROM evil")
            self.fix_calls += 1
            out = ""
            if "/specials" in user.split("Problem (", 1)[-1] or "changes requested" in user:
                out += block("site/menu.html", FIXED_MENU)
            if "html.inline-script" in user:
                out += block("site/contact.html", FIXED_CONTACT)
            return out
        raise AssertionError(f"unexpected agent {agent}")
