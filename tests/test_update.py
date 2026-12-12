"""Tests for the docsify update script (skills/init-docs/scripts/docsify/update.py)
and the release templates it fetches, run against throwaway git repos. The
fetch reads a file:// tree laid out like the release tags, so no test needs the
network.

    python3 -m unittest discover -s tests -k test_update
"""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from test_init import Repo

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "init-docs"
SCRIPTS = SKILL / "scripts" / "docsify"
UPDATE = SCRIPTS / "update.py"
# The release tags as fixtures: <tag>/<path>, each file the template at that tag.
RELEASES = Path(__file__).resolve().parent / "fixtures" / "releases"
V0_4_0 = "1d16b4946bd6"

sys.path.insert(0, str(SCRIPTS))
import template_blocks as tb  # noqa: E402

_NOWHERE = tempfile.TemporaryDirectory()


def run(script, *args, source=None):
    """Run a script, its template fetches pointed at source: by default a
    file:// tree with no tags in it, so nothing reaches the network."""
    env = {**os.environ, "MASTHEAD_TEMPLATE_SOURCE": source or Path(_NOWHERE.name).as_uri()}
    return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True, env=env)


def v0_4_0_template():
    return (RELEASES / "v0.4.0" / tb.RELEASED_PATHS[0]).read_text(encoding="utf-8")


def closed_port_url():
    """An http:// source that refuses connections, standing in for no network."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}"


class Source:
    """A stand-in for the release tags: a file:// tree laid out as <tag>/<path>,
    the way raw.githubusercontent.com serves them."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.url = self.root.as_uri()

    def serve(self, version, text, path=tb.RELEASED_PATHS[0]):
        f = self.root / f"v{version}" / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def close(self):
        self.tmp.cleanup()


class Plugin:
    """A copy of the docsify adapter in a temp dir at a version of its own, so a
    test can make a site from one template and update it with another."""

    def __init__(self, version="0.9.0"):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.skill = self.root / "skills" / "init-docs"
        shutil.copytree(SCRIPTS, self.skill / "scripts" / "docsify")
        shutil.copy(SCRIPTS.parent / "pages_jobs.py", self.skill / "scripts")  # update.py imports it
        (self.skill / "assets" / "docsify").mkdir(parents=True)
        self.template = self.skill / "assets" / "docsify" / "index.html"
        self.version = version
        (self.root / "plugin.yml").write_text(f"version: {version}\n", encoding="utf-8")

    def script(self, name):
        return self.skill / "scripts" / "docsify" / name

    def use(self, template_text):
        """Make template_text the current template."""
        self.template.write_text(template_text, encoding="utf-8")

    def close(self):
        self.tmp.cleanup()


def edit_block(text, block, old, new):
    """Replace the first old after a block's marker with new, leaving the rest
    of the text (the stamp line included) as it was."""
    m = re.search(rf"masthead:block {re.escape(block)}(?![a-z0-9-])", text)
    assert m, block
    at = text.index(old, m.end())
    return text[:at] + new + text[at + len(old):]


def drop_block(text, block):
    """Remove a block's lines, from its marker to the next one."""
    lines = text.split("\n")
    marker = re.compile(r"masthead:block ([a-z0-9-]+)")
    start = next(i for i, l in enumerate(lines) if (m := marker.search(l)) and m.group(1) == block)
    end = next(i for i in range(start + 1, len(lines)) if marker.search(lines[i]))
    return "\n".join(lines[:start] + lines[end:])


class TemplateBlocksTest(unittest.TestCase):
    def test_blocks_rejoin_to_the_template(self):
        text = (SKILL / "assets" / "docsify" / "index.html").read_text(encoding="utf-8")
        blocks = tb.split_blocks(text)
        self.assertEqual("".join(b for _, b in blocks), tb.normalize(text))
        names = [n for n, _ in blocks]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("page-toc", names)


class FetchOriginalTest(unittest.TestCase):
    """fetch_original against a stubbed fetcher: a dict from URL to its text, or
    to the error fetching it raises."""

    ORIGINAL = "<html>\n  <!-- masthead:block one -->\n  <p>one</p>\n</html>\n"

    def setUp(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("MASTHEAD_TEMPLATE_SOURCE", None)

    def url(self, version, path=tb.RELEASED_PATHS[0]):
        return f"{tb.SOURCE}/v{version}/{path}"

    def fetch(self, pages, version="0.4.0"):
        def get(url):
            got = pages.get(url)
            if isinstance(got, Exception):
                raise got
            return got
        return tb.fetch_original(version, tb.fingerprint(self.ORIGINAL), get)

    def test_reads_the_template_at_the_stamps_tag(self):
        self.assertEqual(self.fetch({self.url("0.4.0"): self.ORIGINAL}), (self.ORIGINAL, None))

    def test_reads_a_release_from_before_the_rename(self):
        pages = {self.url("0.3.0", "skills/bootstrap/assets/docsify/index.html"): self.ORIGINAL}
        self.assertEqual(self.fetch(pages, "0.3.0"), (self.ORIGINAL, None))

    def test_a_different_template_at_the_tag_is_a_mismatch(self):
        other = self.ORIGINAL.replace("one</p>", "two</p>")
        text, (cause, note) = self.fetch({self.url("0.4.0"): other})
        self.assertIsNone(text)
        self.assertEqual(cause, "mismatch")
        self.assertIn(tb.fingerprint(other), note)
        self.assertIn(tb.fingerprint(self.ORIGINAL), note)

    def test_no_template_at_the_tag(self):
        text, (cause, note) = self.fetch({})
        self.assertIsNone(text)
        self.assertEqual(cause, "no-tag")
        self.assertIn("v0.4.0", note)

    def test_no_network(self):
        error = urllib.error.URLError(OSError(8, "nodename nor servname provided"))
        text, (cause, note) = self.fetch({self.url("0.4.0"): error})
        self.assertIsNone(text)
        self.assertEqual(cause, "no-network")
        self.assertIn("nodename", note)

    def test_the_v0_4_0_fixture_is_the_release(self):
        text = v0_4_0_template()
        self.assertEqual(tb.fingerprint(text), V0_4_0)
        tagged = subprocess.run(["git", "-C", str(ROOT), "show", f"v0.4.0:{tb.RELEASED_PATHS[0]}"],
                                capture_output=True, text=True)
        if tagged.returncode != 0:
            self.skipTest("no v0.4.0 tag in this checkout")
        self.assertEqual(text, tagged.stdout)


class OldSite:
    """A site made from an older template by a release of its own, then edited.
    The current template drops a block, changes two, and the site edits two."""

    def setUp(self):
        self.plugin = Plugin()
        self.addCleanup(self.plugin.close)
        self.source = Source()
        self.addCleanup(self.source.close)
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        current = (SKILL / "assets" / "docsify" / "index.html").read_text(encoding="utf-8")
        old = drop_block(current, "page-toc")
        old = edit_block(old, "copy-button", "/* ── Copy button", "/* ── Copy button (old)")
        old = edit_block(old, "search", ".sidebar .search {", ".sidebar .search { /* old search */")
        self.current, self.old = current, old
        self.source.serve(self.plugin.version, old)  # the release the site was made by
        self.plugin.use(old)
        r = run(self.plugin.script("init.py"), self.repo.path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.repo.write("docs/favicon.svg", "<svg/>")
        self.plugin.use(current)
        self.index = self.repo.path / "docs" / "index.html"
        site = self.index.read_text(encoding="utf-8")
        site = edit_block(site, "sidebar-layout", ".sidebar {", ".sidebar { /* ours */")
        site = edit_block(site, "search", ".sidebar .search {", ".sidebar .search { /* our search */")
        self.index.write_text(site, encoding="utf-8")

    def update(self, *flags, source=None):
        return run(self.plugin.script("update.py"), self.repo.path, *flags, source=source or self.source.url)


class UpdateTemplateTest(OldSite, unittest.TestCase):
    """The site's original fetched from its release tag, and the site brought current."""

    def statuses(self):
        r = self.update("--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        return {b["block"]: b["status"] for b in json.loads(r.stdout)["template"]["blocks"]}

    def test_classifies_each_block(self):
        self.assertEqual(self.statuses(), {
            "copy-button": "upstream",
            "page-toc": "added",
            "sidebar-layout": "local",
            "search": "conflict",
        })

    def test_report_writes_nothing_and_check_fails(self):
        before = self.index.read_text(encoding="utf-8")
        r = self.update("--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--resolve search=site|template", r.stdout)
        self.assertEqual(self.index.read_text(encoding="utf-8"), before)

    def test_apply_refuses_an_unresolved_conflict(self):
        before = self.index.read_text(encoding="utf-8")
        r = self.update("--apply")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--resolve search=", r.stderr)
        self.assertEqual(self.index.read_text(encoding="utf-8"), before)

    def test_apply_merges_and_restamps(self):
        r = self.update("--apply", "--resolve", "search=site")
        self.assertEqual(r.returncode, 0, r.stderr)
        site = self.index.read_text(encoding="utf-8")
        self.assertIn("masthead:block page-toc", site)
        self.assertNotIn("Copy button (old)", site)
        self.assertIn("/* ours */", site)
        self.assertIn("/* our search */", site)
        self.assertEqual(tb.read_stamp(site)[1], tb.fingerprint(self.current))
        # The new block lands where the template puts it.
        names = [n for n, _ in tb.split_blocks(site)]
        self.assertEqual(names.index("page-toc"), names.index("deep-link-settle") + 2)
        # What's left are the site's own edits, which don't fail --check.
        self.assertEqual(self.statuses(), {"sidebar-layout": "local", "search": "local"})
        self.assertEqual(self.update("--check").returncode, 0)

    def test_resolving_to_the_template_drops_the_local_edit(self):
        r = self.update("--apply", "--resolve", "search=template")
        self.assertEqual(r.returncode, 0, r.stderr)
        site = self.index.read_text(encoding="utf-8")
        self.assertNotIn("/* our search */", site)
        self.assertNotIn("/* old search */", site)


class UpdateFallbackTest(OldSite, unittest.TestCase):
    """When the original can't be had, the site gets one diff and a note naming
    why, never blocks classified against the wrong template."""

    def report(self, source):
        r = self.update("--json", source=source)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["template"]

    def assert_falls_back(self, source, cause, says):
        report = self.report(source)
        self.assertEqual(report["mode"], "unclassified")
        self.assertNotIn("blocks", report)
        self.assertEqual(report["fallback"], cause)
        self.assertIn("/* ours */", report["diff"])
        r = self.update(source=source)
        self.assertIn(f"Note:      {says}", r.stdout)
        self.assertIn("so its blocks can't be classified", r.stdout)
        before = self.index.read_text(encoding="utf-8")
        r = self.update("--apply", source=source)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--adopt", r.stderr)
        self.assertEqual(self.index.read_text(encoding="utf-8"), before)

    def test_a_different_template_at_the_tag(self):
        self.source.serve(self.plugin.version, self.current)
        self.assert_falls_back(self.source.url, "mismatch",
                               f"the v0.9.0 template is {tb.fingerprint(self.current)}, not the stamp's "
                               f"{tb.fingerprint(self.old)}")

    def test_no_such_tag(self):
        nowhere = Source()
        self.addCleanup(nowhere.close)
        self.assert_falls_back(nowhere.url, "no-tag", f"{nowhere.url} has no template at v0.9.0")

    def test_no_network(self):
        url = closed_port_url()
        self.assert_falls_back(url, "no-network", f"couldn't fetch the v0.9.0 template from {url}")


class UpdateMermaidSiteTest(unittest.TestCase):
    """A Mermaid site made from the v0.4.0 template: the scripts block, which
    init.py fills with Mermaid's tags, takes the template's change cleanly."""

    def setUp(self):
        self.plugin = Plugin("0.4.0")
        self.addCleanup(self.plugin.close)
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.repo.write("README.md", "```mermaid\nflowchart LR\n  a --> b\n```\n")
        self.plugin.use(v0_4_0_template())
        r = run(self.plugin.script("init.py"), self.repo.path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.repo.write("docs/favicon.svg", "<svg/>")
        self.plugin.use((SKILL / "assets" / "docsify" / "index.html").read_text(encoding="utf-8"))
        self.index = self.repo.path / "docs" / "index.html"
        self.assertEqual(tb.read_stamp(self.index.read_text(encoding="utf-8")), ("0.4.0", V0_4_0))

    def update(self, *flags):
        return run(self.plugin.script("update.py"), self.repo.path, *flags, source=RELEASES.as_uri())

    def test_scripts_take_the_template_change_without_a_conflict(self):
        r = self.update("--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        statuses = {b["block"]: b["status"] for b in json.loads(r.stdout)["template"]["blocks"]}
        self.assertEqual(statuses.get("scripts"), "upstream")
        self.assertNotIn("conflict", statuses.values())
        r = self.update("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        site = self.index.read_text(encoding="utf-8")
        self.assertIn("mermaid/dist/mermaid.min.js", site)
        self.assertIn("docsify-copy-code@3", site)


class UpdateFromDocsify4Test(unittest.TestCase):
    """A site made from the v0.4.0 template, on docsify 4, with an edit of its
    own, brought onto the current template's docsify 5."""

    def setUp(self):
        self.plugin = Plugin("0.4.0")
        self.addCleanup(self.plugin.close)
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.plugin.use(v0_4_0_template())
        r = run(self.plugin.script("init.py"), self.repo.path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.repo.write("docs/favicon.svg", "<svg/>")
        self.plugin.use((SKILL / "assets" / "docsify" / "index.html").read_text(encoding="utf-8"))
        self.index = self.repo.path / "docs" / "index.html"
        site = self.index.read_text(encoding="utf-8")
        site = edit_block(site, "palettes", "--dracula-pink:       #ff79c6;", "--dracula-pink:       #ff80c0;")
        self.index.write_text(site, encoding="utf-8")

    def update(self, *flags):
        return run(self.plugin.script("update.py"), self.repo.path, *flags, source=RELEASES.as_uri())

    def test_reports_the_move_and_the_blocks_it_keeps(self):
        r = self.update("--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        engine = json.loads(r.stdout)["template"]["engine"]
        self.assertEqual(engine, {"site": 4, "template": 5, "kept": ["palettes"]})
        r = self.update()
        self.assertIn("Engine:    docsify 4; the template is on docsify 5", r.stdout)
        self.assertIn("check each still works there: palettes", r.stdout)
        self.assertEqual(self.update("--check").returncode, 1)

    def test_apply_moves_the_site_to_docsify_5(self):
        r = self.update("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        site = self.index.read_text(encoding="utf-8")
        self.assertIn("docsify@5/dist/docsify.min.js", site)
        for gone in ("docsify@4", "docsify-themeable", "flexible-alerts", "sidebar-collapse", "sidebarDisplayLevel"):
            self.assertNotIn(gone, site)
        self.assertIn("#ff80c0", site)
        r = self.update("--json")
        report = json.loads(r.stdout)["template"]
        self.assertEqual(report["engine"], {"site": 5, "template": 5})
        self.assertEqual({b["block"]: b["status"] for b in report["blocks"]}, {"palettes": "local"})
        self.assertEqual(self.update("--check").returncode, 0)

    def test_unstamped_move_lists_the_blocks_that_differ(self):
        site = self.index.read_text(encoding="utf-8")
        self.index.write_text("\n".join(l for l in site.split("\n") if 'name="generator"' not in l), encoding="utf-8")
        report = json.loads(self.update("--json").stdout)["template"]
        self.assertEqual(report["mode"], "unclassified")
        self.assertIn("carries no stamp", report["note"])
        self.assertIn("palettes", report["engine"]["kept"])
        r = self.update()
        self.assertIn("Note:      the site carries no stamp", r.stdout)
        self.assertIn("Blocks that differ:", r.stdout)


class EngineTest(unittest.TestCase):
    def test_reads_the_major_off_the_core_script(self):
        import update  # noqa: E402  (on the path through template_blocks' directory)
        cases = {
            '<script src="https://cdn.jsdelivr.net/npm/docsify@5/dist/docsify.min.js"></script>': 5,
            '<script src="//cdn.jsdelivr.net/npm/docsify@4/lib/docsify.min.js"></script>': 4,
            '<script src="https://cdn.jsdelivr.net/npm/docsify@4.13.1/lib/docsify.js"></script>': 4,
            '<script src="//cdn.jsdelivr.net/npm/docsify/lib/docsify.min.js"></script>': 4,
            '<script src="https://unpkg.com/docsify/dist/docsify.min.js"></script>': 5,
            '<script src="https://cdn.jsdelivr.net/npm/docsify@4/lib/plugins/search.min.js"></script>': None,
        }
        for html, major in cases.items():
            with self.subTest(html=html):
                self.assertEqual(update.engine_major(html), major)


class UpdateUnstampedTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.assertEqual(self.repo.run().returncode, 0)
        self.index = self.repo.path / "docs" / "index.html"
        site = self.index.read_text(encoding="utf-8")
        site = "\n".join(l for l in site.split("\n") if 'name="generator"' not in l)
        self.index.write_text(site.replace("subMaxLevel: 0", "subMaxLevel: 2"), encoding="utf-8")

    def test_reports_one_unclassified_diff(self):
        r = run(UPDATE, self.repo.path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Stamp:     none", r.stdout)
        self.assertIn("Note:      the site carries no stamp", r.stdout)
        self.assertIn("-      subMaxLevel: 2,", r.stdout)
        self.assertIn("+      subMaxLevel: 0,", r.stdout)

    def test_apply_needs_adopt(self):
        r = run(UPDATE, self.repo.path, "--apply")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--adopt", r.stderr)
        r = run(UPDATE, self.repo.path, "--apply", "--adopt")
        self.assertEqual(r.returncode, 0, r.stderr)
        site = self.index.read_text(encoding="utf-8")
        self.assertIn("subMaxLevel: 0", site)
        self.assertIsNotNone(tb.read_stamp(site))


class UpdateRefusesTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def test_no_hub_points_at_init_docs(self):
        r = run(UPDATE, self.repo.path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("/masthead:init-docs", r.stderr)

    def test_another_owner(self):
        self.repo.write("mkdocs.yml", "site_name: x\n")
        self.repo.write("docs/index.html", "docsify")
        r = run(UPDATE, self.repo.path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("MkDocs", r.stderr)


class FindingsTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.assertEqual(self.repo.run().returncode, 0)
        self.repo.write("docs/favicon.svg", "<svg/>")

    def findings(self):
        r = run(UPDATE, self.repo.path, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        return [(f["rule"], f["file"], f["line"]) for f in json.loads(r.stdout)["findings"]]

    def test_fresh_site_is_clean(self):
        self.assertEqual(self.findings(), [])
        self.assertEqual(run(UPDATE, self.repo.path, "--check").returncode, 0)

    def test_sidebar_rules(self):
        self.repo.write("docs/guide.md", "# Guide\n")
        self.repo.write("docs/users.md", "# Users\n")
        self.repo.write("docs/_sidebar.md", "\n".join([
            "- [Home](/README.md)",
            "- **Basics**",                       # a label beside ...
            "- [Guide](/guide.md)",               # ... a linked section with children: 08a
            "  - [Users](/users.md)",
            "  - [Again](/users.md)",             # shares an href: 08b
            "- [Setup](/?id=setup)",              # a section on the home route: 08c, and no such heading: 12
            "  - [Step](/guide.md#step)",
            "- [Gone](/missing.md)",              # 08d
            "- [Case](/Guide.md)",                # 08d, case only
        ]) + "\n")
        got = self.findings()
        self.assertIn(("LINT-02", "docs/_sidebar.md", 3), got)
        self.assertIn(("LINT-03", "docs/_sidebar.md", 5), got)
        self.assertIn(("LINT-04", "docs/_sidebar.md", 6), got)
        self.assertIn(("LINT-12", "docs/_sidebar.md", 6), got)
        self.assertIn(("LINT-05", "docs/_sidebar.md", 8), got)
        self.assertIn(("LINT-05", "docs/_sidebar.md", 9), got)
        self.assertEqual(len(got), 6, got)

    def test_linked_section_headings(self):
        self.repo.write("docs/changelog.md", "# Changelog\n")
        self.repo.write("docs/guides/README.md", "# Guides\n")
        self.repo.write("docs/guides/install.md", "# Install\n")
        self.repo.write("docs/_sidebar.md", "\n".join([
            "- [Home](/README.md)",
            "- **[Changelog](/changelog.md)**",   # a linked heading: fine
            "- **[Guides](/guides/)**",           # a linked heading with items ...
            "  - [Install](/guides/install.md)",
            "  - [Overview](/guides/)",           # ... that share its href
            "- [**Bold**](/changelog.md)",        # the bold inside the link
        ]) + "\n")
        got = self.findings()
        self.assertIn(("LINT-03", "docs/_sidebar.md", 5), got)
        self.assertIn(("LINT-10", "docs/_sidebar.md", 6), got)
        self.assertEqual(len(got), 2, got)

    def test_page_links_and_reach(self):
        self.repo.write("docs/_sidebar.md", "- [Home](/README.md)\n- [Guides](/guides/)\n")
        self.repo.write("docs/guides/README.md", "# Guides\n\n[Setup](setup)\n")
        self.repo.write("docs/guides/setup.md", "# Setup\n\n![shot](shot.png)\n[src](../../src/x.py)\n"
                                                "```\n[not a link](nowhere.md)\n```\n")
        self.repo.write("docs/orphan.md", "# Orphan\n")
        got = self.findings()
        self.assertIn(("LINT-05", "docs/guides/setup.md", 3), got)   # missing image
        self.assertIn(("LINT-05", "docs/guides/setup.md", 4), got)   # outside docs/
        self.assertIn(("LINT-08", "docs/orphan.md", 1), got)
        # guides/setup.md is reached through the section's index page.
        self.assertNotIn(("LINT-08", "docs/guides/setup.md", 1), got)
        self.assertEqual(len(got), 3, got)

    def test_relative_links_without_relative_path(self):
        index = self.repo.path / "docs" / "index.html"
        index.write_text(index.read_text(encoding="utf-8").replace("relativePath: true", "relativePath: false"),
                         encoding="utf-8")
        self.repo.write("docs/_sidebar.md", "- [Home](/README.md)\n- [Guides](/guides/)\n")
        self.repo.write("docs/guides/README.md", "# Guides\n\n[Setup](setup)\n[Abs](/guides/setup)\n")
        self.repo.write("docs/guides/setup.md", "# Setup\n")
        got = [f for f in self.findings() if f[0] != "LINT-08"]
        self.assertIn(("LINT-06", "docs/guides/README.md", 3), got)
        # The template changed, so the site is behind but has no 08e on the absolute link.
        self.assertEqual([f for f in got if f[0] == "LINT-06"], [("LINT-06", "docs/guides/README.md", 3)])

    def test_sub_max_level_and_favicon(self):
        index = self.repo.path / "docs" / "index.html"
        index.write_text(index.read_text(encoding="utf-8").replace("subMaxLevel: 0", "subMaxLevel: 3"),
                         encoding="utf-8")
        (self.repo.path / "docs" / "favicon.svg").unlink()
        rules = [f[0] for f in self.findings()]
        self.assertEqual(sorted(rules), ["LINT-07", "LINT-09"])

    def test_alerts_docsify_5_does_not_render(self):
        self.repo.write("docs/_sidebar.md", "- [Home](/README.md)\n- [Notes](/notes.md)\n")
        self.repo.write("docs/notes.md", "\n".join([
            "# Notes",
            "> [!NOTE]",                          # GitHub's: fine
            "> Fine.",
            "> [!ATTENTION]",                     # flexible-alerts' type: 11
            "> [!tip|label:Heads up]",            # an option: 11
            "- > [!WARNING|style:flat]",          # a quote in a list item: 11
            "```",
            "> [!ATTENTION]",                     # in a fence: fine
            "```",
        ]) + "\n")
        got = self.findings()
        self.assertEqual(got, [("LINT-11", "docs/notes.md", n) for n in (4, 5, 6)])

    def test_a_site_titled_alert_type_renders(self):
        index = self.repo.path / "docs" / "index.html"
        index.write_text(index.read_text(encoding="utf-8").replace(
            "relativePath: true,", "relativePath: true,\n      calloutTitles: { Deprecated: 'Deprecated' },"),
            encoding="utf-8")
        self.repo.write("docs/_sidebar.md", "- [Home](/README.md)\n- [Notes](/notes.md)\n")
        self.repo.write("docs/notes.md", "\n".join([
            "# Notes",
            "> [!DEPRECATED]",                    # titled by the site: fine
            "> Use `plan` instead.",
            "> [!deprecated|label:Old]",          # titled, but an option: 11
            "> [!EXPERIMENTAL]",                  # not titled: 11
        ]) + "\n")
        got = self.findings()
        self.assertEqual(got, [("LINT-11", "docs/notes.md", n) for n in (4, 5)])

    def test_links_to_heading_ids_docsify_5_does_not_give(self):
        self.repo.write("docs/_sidebar.md", "- [Home](/README.md)\n- [Deploy](/deploy.md)\n")
        self.repo.write("docs/deploy.md", "\n".join([
            "# Deploy",
            "## Build & deploy",                      # docsify 4: build-amp-deploy; 5: build--deploy
            "## Plan - then build",                   # 4: plan-then-build; 5: plan---then-build
            "## What's new?",                         # 4: what39s-new; 5: whats-new
            "## Read the [glossary](deploy.md)",      # read-the-glossary on both
            "## Rollback :id=undo",                   # the author's own id
            "## Notes",
            "## Notes",                               # a repeat: notes-1
            '<a id="pinned"></a>',
            "```",
            "## Not a heading",
            "```",
            "[a](?id=build-amp-deploy)",              # 12, near build--deploy
            "[b](?id=build--deploy)",
            "[c](/deploy.md?id=plan-then-build)",     # 12
            "[d](#/deploy?id=whats-new)",
            "[e](deploy.md?id=read-the-glossary)",
            "[f](?id=undo) [g](?id=notes-1) [h](?id=pinned)",
            "[i](?id=not-a-heading)",                 # 12: fenced
        ]) + "\n")
        got = self.findings()
        self.assertEqual(got, [("LINT-12", "docs/deploy.md", n) for n in (13, 15, 19)])
        r = run(UPDATE, self.repo.path)
        self.assertIn("docsify 5 gives docs/deploy.md no id `build-amp-deploy` (nearest: `build--deploy`)", r.stdout)

    def test_slugify5_matches_docsify(self):
        import update  # noqa: E402
        # Each pair as docsify 5.1.0 renders it (checked in a browser).
        cases = {
            "Plain heading": "plain-heading", "Build & deploy": "build--deploy",
            "Plan - then build": "plan---then-build", "🚀 Launch": "-launch",
            "Read the [glossary](glossary.md)": "read-the-glossary", "`--dry-run` flag": "--dry-run-flag",
            "What's new?": "whats-new", "Café menu": "café-menu", "Step 1: install": "step-1-install",
            "C# and .NET": "c-and-net",
        }
        for heading, slug in cases.items():
            with self.subTest(heading=heading):
                self.assertEqual(update.slugify5(heading), slug)

    def test_spec_copy_counts_as_present(self):
        self.repo.write("SPEC.md", "# Spec\n")
        self.repo.write("docs/_sidebar.md", "- [Home](/README.md)\n- [Requirements](/SPEC.md)\n")
        self.assertEqual(self.findings(), [])


if __name__ == "__main__":
    unittest.main()
