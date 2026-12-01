"""Browser tests for the docsify template: scaffold a site from the working
tree's template, serve it, and drive it in Chromium.

The unit tests check what init.py and update.py write; these check what a
reader gets. They load the template's CDN scripts for real, so a version bump
that moves a URL, changes a plugin's markup, or breaks the theme shows up here.

    just test-browser                       # installs Chromium on first run
    MASTHEAD_SHOTS=/some/dir just test-browser   # also keep screenshots

They need the network and the `playwright` package, so plain `just test`
skips them.
"""

import functools
import http.server
import json
import os
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # plain `python3 -m unittest` without playwright
    sync_playwright = None

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "init-docs" / "scripts" / "docsify"
INIT = SCRIPTS / "init.py"
CDN_HOSTS = ("cdn.jsdelivr.net", "unpkg.com", "fonts.googleapis.com", "fonts.gstatic.com")

HOME = """\
# Widget

Widget turns a list of parts into an assembly plan.

## Install

```bash
pip install widget --index-url https://example.com/simple/
```

> [!NOTE]
> The plan is written to `plan.yml` next to the parts list.

## Configure

```yaml
parts:
  - name: bolt
    count: 4
```

| Option | Default |
| ------ | ------- |
| `--out` | `plan.yml` |

## How it fits

```mermaid
flowchart LR
  parts[Parts list] --> plan[Plan] --> build[Build]
```
"""

GUIDE = """\
# Guide

## Run a plan

```bash
widget run plan.yml
```

> [!TIP]
> Pass `--dry-run` to print the steps without running them.
"""

SIDEBAR = """\
- [Home](/)
- [Guide](guide.md)
"""

FAVICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16"/></svg>'


def scaffold(path):
    def sh(*args):
        subprocess.run(args, cwd=path, check=True, capture_output=True, text=True)

    sh("git", "init", "-q", "-b", "main")
    sh("git", "remote", "add", "origin", "git@github.com:example-org/widget.git")
    (path / "README.md").write_text(HOME, encoding="utf-8")  # mermaid detection reads the repo
    sh("git", "add", "README.md")
    subprocess.run([sys.executable, str(INIT), str(path)], check=True, capture_output=True, text=True)
    docs = path / "docs"
    (docs / "README.md").write_text(HOME, encoding="utf-8")
    (docs / "guide.md").write_text(GUIDE, encoding="utf-8")
    (docs / "_sidebar.md").write_text(SIDEBAR, encoding="utf-8")
    (docs / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    return docs


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipIf(sync_playwright is None, "playwright isn't installed; run `just test-browser`")
class SiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        repo = Path(cls.tmp.name) / "widget"
        repo.mkdir()
        docs = scaffold(repo)
        handler = functools.partial(QuietHandler, directory=str(docs))
        cls.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}/"
        cls.shots = Path(os.environ["MASTHEAD_SHOTS"]) if os.environ.get("MASTHEAD_SHOTS") else None
        if cls.shots:
            cls.shots.mkdir(parents=True, exist_ok=True)
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def setUp(self):
        self.context = self.browser.new_context(permissions=["clipboard-read", "clipboard-write"])
        self.page = None
        self.errors, self.failed = [], []

    def tearDown(self):
        self.context.close()

    def open(self, route="#/", theme="dark", width=1280):
        """Load the site in a new page. Reusing one would make a second open of
        the same route a hash change, which reloads neither the theme nor the
        width the page started with."""
        if self.page:
            self.page.close()
        self.page = page = self.context.new_page()
        page.set_viewport_size({"width": width, "height": 900})
        page.on("console", lambda m: m.type == "error" and self.errors.append(m.text))
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("requestfailed", lambda r: self.failed.append(f"{r.url} ({r.failure})"))
        page.on("response", lambda r: r.status >= 400 and self.failed.append(f"{r.url} ({r.status})"))
        page.add_init_script(
            f"localStorage.setItem('docsify-theme:' + location.pathname.replace(/\\/+$/, ''), {json.dumps(theme)})"
        )
        page.goto(self.base + route)
        self.page.wait_for_selector(".markdown-section h1")
        self.page.wait_for_load_state("networkidle")

    def shot(self, name, target=None):
        if self.shots:
            (target or self.page).screenshot(path=str(self.shots / f"{name}.png"))

    def run_check(self, script):
        return self.page.evaluate((SCRIPTS / script).read_text(encoding="utf-8"))

    # ── Loading ──────────────────────────────────────────────

    def test_every_script_and_stylesheet_loads(self):
        for theme in ("dark", "light"):
            with self.subTest(theme=theme):
                self.open(theme=theme)
                self.page.wait_for_selector(".mermaid svg")
                self.shot(f"home-{theme}")
                self.assertEqual(self.failed, [], "requests that failed")
                self.assertEqual(self.errors, [], "console errors")
                self.errors.clear()

    def test_pages_have_no_horizontal_scroll(self):
        for width in (1280, 390):
            with self.subTest(width=width):
                self.open(width=width)
                over = self.page.evaluate(
                    "document.documentElement.scrollWidth - document.documentElement.clientWidth"
                )
                self.assertLessEqual(over, 0)
                self.shot(f"home-{width}")

    # ── Copy button ──────────────────────────────────────────

    def test_every_code_block_has_a_named_copy_button(self):
        self.open()
        blocks = self.page.locator(".markdown-section pre[data-lang]").count()
        self.assertGreater(blocks, 0)
        named = self.page.get_by_role("button", name="Copy to clipboard").count()
        self.assertEqual(named, blocks, "each block's button needs an accessible name")

    def test_copy_button_shows_on_hover_and_keyboard_focus(self):
        self.open()
        pre = self.page.locator(".markdown-section pre[data-lang]").first
        button = pre.locator(".docsify-copy-code-button")
        opacity = lambda: float(button.evaluate("b => getComputedStyle(b).opacity"))
        self.assertEqual(opacity(), 0)
        pre.hover()
        self.page.wait_for_timeout(300)
        self.assertEqual(opacity(), 1)
        self.shot("copy-hover", pre)
        box, pre_box = button.bounding_box(), pre.bounding_box()
        self.assertLessEqual(box["x"] + box["width"], pre_box["x"] + pre_box["width"])
        self.assertGreaterEqual(box["y"], pre_box["y"])

        self.page.mouse.move(0, 0)
        while not button.evaluate("b => b === document.activeElement"):
            self.page.keyboard.press("Tab")
        self.page.wait_for_timeout(300)
        self.assertEqual(opacity(), 1)
        self.assertNotEqual(button.evaluate("b => getComputedStyle(b).outlineStyle"), "none")
        self.shot("copy-focus", pre)

    def test_copy_puts_the_code_on_the_clipboard_and_says_so(self):
        self.open()
        pre = self.page.locator(".markdown-section pre[data-lang]").first
        code = pre.locator("code").inner_text()
        button = pre.locator(".docsify-copy-code-button")
        pre.hover()
        button.click()
        self.assertIn("success", button.get_attribute("class"))
        self.shot("copy-success", pre)
        clip = self.page.evaluate("navigator.clipboard.readText()")
        self.assertEqual(clip.strip(), code.strip())
        live = pre.locator("[aria-live]")
        self.assertEqual(live.count(), 1, "the button announces the copy to screen readers")
        self.assertEqual(live.inner_text(), "Copied")

    # ── Plugins ──────────────────────────────────────────────

    def test_alerts_render(self):
        self.open()
        self.assertGreater(self.page.locator(".markdown-section .alert.callout, .markdown-section .alert").count(), 0)
        self.assertEqual(self.page.locator(".markdown-section blockquote:has-text('[!NOTE]')").count(), 0)

    def test_theme_toggle_redraws_mermaid(self):
        self.open(theme="light")
        self.page.wait_for_selector(".mermaid svg")
        svg_id = lambda: self.page.locator(".mermaid svg").get_attribute("id")
        before = svg_id()
        self.page.locator(".theme-toggle").click()
        self.page.wait_for_function(f"document.querySelector('.mermaid svg')?.id !== {json.dumps(before)}")
        self.assertEqual(self.page.locator(".mermaid svg").count(), 1)
        self.shot("mermaid-toggled-dark", self.page.locator(".mermaid"))
        self.assertEqual(self.errors, [])

    def test_contrast_meets_wcag_aa(self):
        self.open()
        self.page.wait_for_selector(".mermaid svg")
        result = self.run_check("check-contrast.js")
        self.assertEqual(result["problems"], [], json.dumps(result["problems"], indent=2))

    def test_search_results_read_right_and_land(self):
        self.open()
        result = self.run_check("check-search.js")
        self.assertGreater(result["headings"], 0)
        self.assertEqual(result["problems"], [], json.dumps(result["problems"], indent=2))


if __name__ == "__main__":
    unittest.main()
