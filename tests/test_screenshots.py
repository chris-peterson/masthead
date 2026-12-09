"""Tests for the parts of the screenshot script (skills/init-docs/scripts/docsify/
screenshots.py) that need no browser: which pages it shoots, and how it pairs a
run with an earlier one. tests/browser drives the capture itself.

    python3 -m unittest discover -s tests -k test_screenshots
"""

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "init-docs" / "scripts" / "docsify"
sys.path.insert(0, str(SCRIPTS))
import screenshots  # noqa: E402

SIDEBAR = """\
- [Home](/)
- **Guides**
  - [Install](install.md)
  - [Configure](/guides/configure?id=options)
  - [Configure again](guides/configure.md)
- [Reference](reference/README.md)
- [Source](https://example.com/acme/widget)
- [Top](#top)
"""


def shot(name, errors=(), failed=(), not_found=False):
    return {"name": name, "route": "/", "theme": "dark", "width": 1280,
            "errors": list(errors), "failed_requests": list(failed), "not_found": not_found}


class RoutesTest(unittest.TestCase):
    def test_every_sidebar_page_once_in_order_and_nothing_off_site(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            (docs / "_sidebar.md").write_text(SIDEBAR, encoding="utf-8")
            self.assertEqual(screenshots.routes(docs),
                             ["/", "/install", "/guides/configure", "/reference/"])

    def test_a_site_without_a_sidebar_gets_its_home_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(screenshots.routes(Path(tmp)), ["/"])

    def test_each_page_in_both_themes_and_home_at_phone_width(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            (docs / "_sidebar.md").write_text("- [Install](install.md)\n", encoding="utf-8")
            names = [s[0] for s in screenshots.shots(docs)]
        self.assertEqual(names, ["home--light", "home--dark", "install--light", "install--dark",
                                 "home--light--390px", "home--dark--390px"])


class CompareTest(unittest.TestCase):
    def test_a_problem_already_there_before_is_not_new(self):
        before = [shot("home--dark", failed=["/css/theme.css (404)"])]
        after = [shot("home--dark", failed=["/css/theme.css (404)"])]
        self.assertEqual(screenshots.regressions(before, after), {})

    def test_a_problem_the_change_brought_is_new(self):
        before = [shot("home--dark"), shot("install--dark")]
        after = [shot("home--dark", errors=["TypeError: x is undefined"]), shot("install--dark", not_found=True)]
        self.assertEqual(screenshots.regressions(before, after), {
            "home--dark": ["error: TypeError: x is undefined"],
            "install--dark": ["docsify's not-found page"],
        })

    def test_the_page_pairs_each_shot_with_its_before_and_flags_what_is_new(self):
        before = [shot("home--dark"), shot("gone--dark")]
        after = [shot("home--dark", not_found=True)]
        page = screenshots.compare_page(Path("/x/before"), Path("/x/after"), before, after)
        self.assertIn('src="../before/home--dark.png"', page)
        self.assertIn('src="home--dark.png"', page)
        self.assertIn('id="gone--dark"', page)  # a page the change lost still shows
        self.assertEqual(page.count('class="name flag"'), 1)


if __name__ == "__main__":
    unittest.main()
