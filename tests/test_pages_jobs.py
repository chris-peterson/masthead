"""Tests for the Pages-job detector (skills/init-docs/scripts/pages_jobs.py), the
hook that brings the branch-preview guidance (hooks/pages-guidance.py), and the
LINT-13 finding update.py builds on the same detector.

    python3 -m unittest discover -s tests -k test_pages_jobs
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_init import Repo
from test_update import UPDATE, run

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "init-docs" / "scripts"
HOOK = ROOT / "hooks" / "pages-guidance.py"
REFERENCE = ROOT / "skills" / "init-docs" / "references" / "ci-integration.md"

sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "docsify"))
import init  # noqa: E402
import pages_jobs  # noqa: E402

MANUAL_ANY_BRANCH = """\
pages:
  stage: deploy
  script:
    - cp -r docs public
  pages: true
  rules:
    - when: manual   # anyone can run it, on any branch
"""


class Pipeline:
    def setUp(self):
        self.repo = Repo(origin="git@gitlab.example.com:group/widget.git")
        self.addCleanup(self.repo.close)

    def jobs(self, text=None, files=None):
        if text is not None:
            self.repo.write(".gitlab-ci.yml", text)
        for rel, body in (files or {}).items():
            self.repo.write(rel, body)
        return [(j["file"], j["line"], j["name"], j["status"]) for j in pages_jobs.pages_jobs(self.repo.path, "main")]


class DetectorTest(Pipeline, unittest.TestCase):
    def test_no_pipeline(self):
        self.assertEqual(pages_jobs.pages_jobs(self.repo.path, "main"), [])

    def test_no_pages_job(self):
        self.assertEqual(self.jobs("stages: [test]\nbuild:\n  script: [make]\n"), [])

    def test_default_branch_only(self):
        self.assertEqual(self.jobs(init.gitlab_pages_job("", previews=False)),
                         [(".gitlab-ci.yml", 1, "pages", "default-only")])

    def test_manual_on_any_branch(self):
        self.assertEqual(self.jobs(MANUAL_ANY_BRANCH), [(".gitlab-ci.yml", 1, "pages", "off-default")])

    def test_previews_job(self):
        self.assertEqual(self.jobs(init.gitlab_pages_job("SPEC.md", previews=True)),
                         [(".gitlab-ci.yml", 1, "pages", "previews")])

    def test_keyword_job_with_no_rules(self):
        self.assertEqual(self.jobs("build:\n  script: [make]\n\ndeploy-docs:\n  pages: true\n  script: [x]\n"),
                         [(".gitlab-ci.yml", 4, "deploy-docs", "off-default")])

    def test_pages_false_is_not_a_pages_job(self):
        self.assertEqual(self.jobs("pages:\n  pages: false\n  script: [x]\n"), [])

    def test_rule_shapes(self):
        cases = {
            "    - if: '$CI_COMMIT_BRANCH == \"main\"'\n": "default-only",
            "    - if: $CI_DEFAULT_BRANCH == $CI_COMMIT_REF_NAME && $DOCS\n": "default-only",
            "    - if: $CI_COMMIT_TAG\n": "default-only",
            "    - if: $CI_MERGE_REQUEST_ID\n      when: never\n    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH\n": "default-only",
            "    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH || $FORCE\n": "off-default",
            "    - if: $CI_COMMIT_BRANCH\n": "off-default",
            "    - changes: [docs/**/*]\n": "off-default",
        }
        for rules, want in cases.items():
            with self.subTest(rules=rules):
                got = self.jobs(f"pages:\n  script: [x]\n  rules:\n{rules}")
                self.assertEqual(got[0][3], want)

    def test_only(self):
        self.assertEqual(self.jobs("pages:\n  script: [x]\n  only:\n    - main\n")[0][3], "default-only")
        self.assertEqual(self.jobs("pages:\n  script: [x]\n  only: [branches]\n")[0][3], "off-default")

    def test_extends(self):
        got = self.jobs(".publish:\n  pages: true\n  rules:\n    - if: $CI_COMMIT_BRANCH\n\ndocs:\n  extends: .publish\n")
        self.assertEqual(got, [(".gitlab-ci.yml", 6, "docs", "off-default")])

    def test_workflow_rules_limit_the_pipeline(self):
        got = self.jobs("workflow:\n  rules:\n    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH\n\n"
                        "pages:\n  script: [x]\n")
        self.assertEqual(got, [(".gitlab-ci.yml", 5, "pages", "default-only")])

    def test_local_includes(self):
        got = self.jobs(
            "include:\n  - local: /ci/docs.yml\n  - project: other/group\n    file: shared.yml\n"
            "  - remote: https://example.com/x.yml\n  - 'ci/extra-*.yml'\n",
            {"ci/docs.yml": "include: ci/nested.yml\n",
             "ci/nested.yml": MANUAL_ANY_BRANCH,
             "ci/extra-1.yml": "deploy-docs:\n  pages: true\n  script: [x]\n"},
        )
        self.assertCountEqual(got, [("ci/nested.yml", 1, "pages", "off-default"),
                                    ("ci/extra-1.yml", 1, "deploy-docs", "off-default")])


class ReferenceTest(unittest.TestCase):
    def test_reference_shows_the_previews_job_init_writes(self):
        text = REFERENCE.read_text(encoding="utf-8")
        blocks = re.findall(r"```yaml\n(.*?)```", text, re.S)
        self.assertIn(init.gitlab_pages_job("", previews=True), blocks)


class HookTest(Pipeline, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.data = tempfile.TemporaryDirectory()
        self.addCleanup(self.data.cleanup)

    def hook(self, mode, event):
        env = {**os.environ, "CLAUDE_PLUGIN_DATA": self.data.name}
        r = subprocess.run([sys.executable, str(HOOK), mode], input=json.dumps(event),
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else None

    def read(self, rel=".gitlab-ci.yml", session="s1"):
        return self.hook("post-tool-use", {"session_id": session, "tool_name": "Read", "cwd": str(self.repo.path),
                                           "tool_input": {"file_path": str(self.repo.path / rel)}})

    def test_names_the_problem_once_per_session(self):
        self.repo.write(".gitlab-ci.yml", MANUAL_ANY_BRANCH)
        got = self.read()
        self.assertIn("`.gitlab-ci.yml:1`, job `pages` can run on a branch other than", got)
        self.assertIn("## Branch previews", got)
        self.assertIn("path_prefix", got)
        self.assertIsNone(self.read())
        self.assertIsNotNone(self.read(session="s2"))

    def test_again_after_compaction(self):
        self.repo.write(".gitlab-ci.yml", MANUAL_ANY_BRANCH)
        self.assertIsNotNone(self.read())
        self.hook("after-compact", {"session_id": "s1", "source": "compact"})
        self.assertIsNotNone(self.read())

    def test_silent_without_a_pages_job_or_with_previews(self):
        self.repo.write(".gitlab-ci.yml", "build:\n  script: [make]\n")
        self.assertIsNone(self.read())
        self.repo.write(".gitlab-ci.yml", init.gitlab_pages_job("", previews=True))
        self.assertIsNone(self.read())

    def test_default_only_job_gets_the_guidance_without_the_alarm(self):
        self.repo.write(".gitlab-ci.yml", init.gitlab_pages_job("", previews=False))
        got = self.read()
        self.assertIn("publishes from", got)
        self.assertNotIn("can run on a branch other than", got)

    def test_included_file_and_bash(self):
        self.repo.write(".gitlab-ci.yml", "include:\n  - local: ci/docs.yml\n")
        self.repo.write("ci/docs.yml", MANUAL_ANY_BRANCH)
        self.assertIn("`ci/docs.yml:1`", self.read("ci/docs.yml"))
        got = self.hook("post-tool-use", {"session_id": "s3", "tool_name": "Bash", "cwd": str(self.repo.path),
                                          "tool_input": {"command": "sed -n 1,20p ci/docs.yml"}})
        self.assertIn("`ci/docs.yml:1`", got)

    def test_other_files_are_ignored(self):
        self.repo.write(".gitlab-ci.yml", MANUAL_ANY_BRANCH)
        self.repo.write("README.md", "# widget\n")
        self.assertIsNone(self.read("README.md"))
        self.assertIsNone(self.hook("post-tool-use", {"session_id": "s4", "tool_name": "Bash",
                                                      "cwd": str(self.repo.path),
                                                      "tool_input": {"command": "ls"}}))


class FindingTest(Pipeline, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.repo.run().returncode, 0)  # scaffolds the site and a default-branch pages job
        self.repo.write("docs/favicon.svg", "<svg/>")

    def findings(self):
        r = run(UPDATE, self.repo.path, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        return [(f["rule"], f["file"], f["line"], f["reference"]) for f in json.loads(r.stdout)["findings"]]

    def test_default_branch_job_is_not_a_finding(self):
        self.assertEqual(self.findings(), [])

    def test_job_that_publishes_over_the_live_site(self):
        self.repo.write(".gitlab-ci.yml", "stages: [deploy]\n\n" + MANUAL_ANY_BRANCH)
        self.assertEqual(self.findings(), [("LINT-13", ".gitlab-ci.yml", 3,
                                            'skills/init-docs/references/ci-integration.md, "Branch previews"')])
        self.assertEqual(run(UPDATE, self.repo.path, "--check").returncode, 1)


if __name__ == "__main__":
    unittest.main()
