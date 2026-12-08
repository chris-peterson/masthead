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

> [!DEPRECATED]
> `widget build` still works, and runs `widget run`.

## Read the [glossary](glossary.md) and `plan.yml`

Search titles a linked heading with its text, not its markdown.

## <img src="favicon.svg" width="16" alt=""> Icons in headings

docsify trims a heading before it strips the image, so its id starts with a dash.
"""

LINKED = """\
# Linked

A page the sidebar reaches through a linked heading.
"""

REFERENCE = "# Reference\n\nThe pages that look things up.\n"
GLOSSARY = "# Glossary\n\nA plan is the list of steps that builds an assembly.\n"

FILLER = "\n".join(f"Paragraph {i} keeps the target below the fold.\n" for i in range(40))

# Links into the same page from an SVG chart and a mermaid `click`, and a
# target below diagrams that reach their size only after docsify has scrolled.
LINKS = f"""\
# Links

<svg width="200" height="40" role="img"><a href="#/links?id=target"><text x="0" y="20">To the target</text></a></svg>

```mermaid
flowchart TD
  a[First] --> b[Second] --> c[Third] --> d[Fourth] --> e[Fifth]
  click e "#/links?id=target"
```

```mermaid
flowchart TD
  f[Sixth] --> g[Seventh] --> h[Eighth] --> i[Ninth]
```

{FILLER}

## Target

The section the links land on.

{FILLER}

## Build & deploy :id=build-amp-deploy

A heading that keeps the id docsify 4 gave it, so links made then still land.

{FILLER}
"""

# Headings named like identifiers: long, hyphenated, and nested, the shape
# that wrapped at every hyphen in a fixed-width rail. The last is longer than
# any rail should grow to hold.
TOC = """\
# Groups

## widget-platform

### acme-widget-platform-admin

## parts-catalog

### acme-parts-catalog-admin

## assembly-events

### acme-assembly-events-r53-users

### acme-supplier-systems

## an-identifier-name-far-too-long-for-any-contents-rail-to-hold-on-one-line
"""

SIDEBAR = """\
- [Home](/)
- **Guides**
  - [Guide](guide.md)
  - [Links](links.md)
- **[Reference](reference.md)**
  - [Glossary](glossary.md)
- **[Linked](linked.md)**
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
    (docs / "linked.md").write_text(LINKED, encoding="utf-8")
    (docs / "links.md").write_text(LINKS, encoding="utf-8")
    (docs / "reference.md").write_text(REFERENCE, encoding="utf-8")
    (docs / "glossary.md").write_text(GLOSSARY, encoding="utf-8")
    (docs / "toc.md").write_text(TOC, encoding="utf-8")
    (docs / "_sidebar.md").write_text(SIDEBAR, encoding="utf-8")
    (docs / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    index = docs / "index.html"  # a type of the site's own, titled the way a site does it
    index.write_text(index.read_text(encoding="utf-8").replace(
        "relativePath: true,", "relativePath: true,\n      calloutTitles: { deprecated: 'Deprecated' },", 1),
        encoding="utf-8")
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

    # ── Page contents rail ───────────────────────────────────

    def toc_rows(self, width=1280):
        self.open("#/toc", width=width)
        self.page.wait_for_selector(".page-toc a")
        return self.page.evaluate("""() => {
            const rail = document.querySelector('.page-toc');
            const content = document.querySelector('main > .content');
            return {
                rail: rail.getBoundingClientRect().width,
                padding: parseFloat(getComputedStyle(content).paddingRight),
                rows: [...rail.querySelectorAll('a')].map(a => ({
                    text: a.textContent,
                    lines: Math.round((a.clientHeight - parseFloat(getComputedStyle(a).paddingTop)
                        - parseFloat(getComputedStyle(a).paddingBottom))
                        / parseFloat(getComputedStyle(a).lineHeight)),
                    clipped: a.scrollWidth > a.clientWidth,
                    title: a.title,
                })),
            };
        }""")

    def test_contents_rows_keep_to_one_line(self):
        for width in (1280, 1600):
            with self.subTest(width=width):
                toc = self.toc_rows(width)
                self.shot(f"toc-{width}")
                for row in toc["rows"]:
                    self.assertEqual(row["lines"], 1, row["text"])

    def test_contents_rail_grows_to_fit_its_rows(self):
        toc = self.toc_rows()
        fits = [r for r in toc["rows"] if not r["text"].startswith("an-identifier")]
        self.assertEqual([r["text"] for r in fits if r["clipped"]], [], "rows cut short")
        self.assertEqual(toc["padding"], toc["rail"], "content clears the rail")

    def test_a_row_too_long_for_the_rail_is_titled(self):
        toc = self.toc_rows()
        long = next(r for r in toc["rows"] if r["text"].startswith("an-identifier"))
        self.assertTrue(long["clipped"])
        self.assertEqual(long["title"], long["text"])
        self.assertEqual([r["text"] for r in toc["rows"] if r["title"] and not r["clipped"]], [])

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

    def test_alerts_render_with_a_title_in_words(self):
        self.open()
        callouts = self.page.locator(".markdown-section .callout")
        self.assertEqual(callouts.count(), 1)
        self.assertEqual(callouts.locator(".callout-title").inner_text(), "Note")
        self.assertNotIn("[!NOTE]", callouts.inner_text())
        self.shot("callout-note", callouts)
        self.open("#/guide")
        self.assertEqual(self.page.locator(".markdown-section .callout.tip .callout-title").inner_text(), "Tip")
        own = self.page.locator(".markdown-section .callout.deprecated")
        self.assertEqual(own.locator(".callout-title").inner_text(), "Deprecated")
        self.assertNotIn("[!DEPRECATED]", own.inner_text())
        self.shot("callout-own-type", own)

    # ── Sidebar ──────────────────────────────────────────────

    def test_section_labels_group_their_entries(self):
        self.open()
        groups = self.page.locator(".sidebar-nav li.group")
        self.assertEqual(groups.locator("> p").all_inner_texts(), ["GUIDES", "REFERENCE"])
        self.assertTrue(groups.first.locator("a[href='#/guide']").is_visible())
        self.assertTrue(groups.last.locator("a[href='#/glossary']").is_visible())
        self.shot("sidebar", self.page.locator(".sidebar"))

    def test_linked_headings_keep_their_titles_and_light_up(self):
        # A label is uppercased in CSS; docsify titles a link, and the page it
        # opens, from the link's rendered text.
        for route, name in (("#/linked", "Linked"), ("#/reference", "Reference")):
            with self.subTest(heading=name):
                link = lambda: self.page.locator(f".sidebar-nav strong > a[href='{route}']")
                self.open("#/guide")
                self.assertEqual(link().get_attribute("title"), name)
                color = lambda: link().evaluate("e => getComputedStyle(e).color")
                elsewhere = color()
                self.open(route)
                self.assertEqual(self.page.title(), f"{name} - widget")
                self.assertEqual(link().get_attribute("title"), name)
                self.assertNotEqual(color(), elsewhere, "the open page's heading takes the active color")
                self.shot(f"sidebar-{name.lower()}-open", self.page.locator(".sidebar"))

    def test_the_page_binds_no_keys(self):
        self.open()
        for key in ("/", "Control+k", "Meta+k", "\\"):
            with self.subTest(key=key):
                self.page.locator(".markdown-section h1").click()
                self.page.keyboard.press(key)
                self.page.wait_for_timeout(300)
                self.assertFalse(self.page.evaluate("document.activeElement.matches('.search input')"))
                self.assertTrue(self.page.locator(".sidebar").is_visible())
        self.assertFalse(self.page.locator(".search .kbd-group").is_visible())

    def test_search_results_replace_the_nav(self):
        self.open()
        self.page.locator(".search input").fill("assembly")
        self.page.wait_for_selector(".search .matching-post")
        self.assertFalse(self.page.locator(".sidebar-nav").is_visible())
        # The snippet is clamped to two lines, so a stray padding rule that
        # squeezes it shows as a word per line with the match cut off.
        lines = self.page.evaluate("""() => {
          const r = document.createRange();
          r.selectNodeContents(document.querySelector('.search .matching-post .content'));
          return new Set([...r.getClientRects()].map((x) => Math.round(x.y))).size;
        }""")
        self.assertLessEqual(lines, 2)
        self.assertTrue(self.page.locator(".search .matching-post mark", has_text="assembly").first.is_visible())
        self.shot("search-results", self.page.locator(".sidebar"))
        self.page.locator(".search input").fill("")
        self.page.wait_for_selector(".sidebar-nav", state="visible")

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

    # ── Deep links ───────────────────────────────────────────

    def target_top(self):
        """Where the #target heading sits once the page stops scrolling."""
        self.page.wait_for_function("""() => new Promise((done) => {
          let last = -1, still = 0;
          (function tick() {
            still = window.scrollY === last ? still + 1 : 0;
            last = window.scrollY;
            still > 20 ? done(true) : requestAnimationFrame(tick);
          })();
        })""")
        return self.page.evaluate("document.getElementById('target').getBoundingClientRect().top")

    def test_deep_link_lands_below_diagrams(self):
        self.open("#/links?id=target")
        self.page.wait_for_function("document.querySelectorAll('.mermaid svg').length === 2")
        self.assertLess(abs(self.target_top()), 40)

    def test_a_pinned_heading_id_still_lands(self):
        self.open("#/links?id=build-amp-deploy")
        self.page.wait_for_function("document.querySelectorAll('.mermaid svg').length === 2")
        self.page.wait_for_function("""() => new Promise((done) => {
          let last = -1, still = 0;
          (function tick() {
            still = window.scrollY === last ? still + 1 : 0;
            last = window.scrollY;
            still > 20 ? done(true) : requestAnimationFrame(tick);
          })();
        })""")
        top = self.page.evaluate("document.getElementById('build-amp-deploy').getBoundingClientRect().top")
        self.assertLess(abs(top), 40)
        self.assertEqual(self.page.locator("#build-amp-deploy").inner_text().strip(), "Build & deploy")

    def test_svg_link_scrolls_to_its_heading(self):
        self.open("#/links")
        self.page.wait_for_function("document.querySelectorAll('.mermaid svg').length === 2")
        self.page.locator(".markdown-section > p svg a, .markdown-section svg:not(.mermaid svg) a").first.click()
        self.assertLess(abs(self.target_top()), 40)
        self.assertEqual(self.errors, [])

    def test_mermaid_click_link_scrolls_to_its_heading(self):
        self.open("#/links")
        self.page.wait_for_function("document.querySelectorAll('.mermaid svg').length === 2")
        self.page.locator(".mermaid a").first.click()
        self.assertLess(abs(self.target_top()), 40)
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
