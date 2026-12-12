# masthead spec coverage status

Tracking status of the requirements declared in [`SPEC.md`](SPEC.md).
Maintained by `/sextant:spec-status`.

**Last audit:** 2026-12-12
**Spec version:** unversioned
**Plugin version:** 0.6.0
**Coverage:** 86 Covered, 0 Partial, 0 Missing/Contradicts

The first 42 requirements were reverse-engineered from the code as it stood at
v0.1.0. SCAFFOLD-15 and PUBLISH-06 through PUBLISH-14 were added with the change
that implements them.

## Status by category

| Prefix | Count | Status | Notes |
|--------|------:|--------|-------|
| ENGINE-01..04 | 4 | All Covered | `skills/init-docs/SKILL.md` (How this skill is split; 1. Pick the engine) |
| SCAFFOLD-01..15 | 15 | All Covered | `skills/init-docs/scripts/docsify/init.py` (`main`, `other_owner`, `detect_host_and_url`, `render_index`, `detect_langs`, `uses_mermaid`, `seed_sidebar`, `seed_readme`, `ensure_justfile`, `detect_spec`, `ignore_spec_copy`); theme and site features in `skills/init-docs/assets/docsify/index.html` |
| SCAFFOLD-16..17 | 2 | All Covered | `skills/init-docs/scripts/docsify/template_blocks.py` (`generator`, `fingerprint`); `init.py` (`main`); the `page-toc` and `page-toc-style` blocks of `assets/docsify/index.html` |
| AUDIENCE-01..06 | 6 | All Covered | `skills/init-docs/SKILL.md` (4. Sort the existing docs by audience) |
| EVENTS-01..03 | 3 | All Covered | `scripts/announce.sh`; `skills/init-docs/SKILL.md` (step 4). EVENTS-02..03 cite the suite contract rather than restate it; `DeclaredPublishesTest` holds the declaration to the skill that emits it |
| CONTENT-01..04 | 4 | All Covered | `skills/init-docs/SKILL.md` (steps 5 to 8) |
| PUBLISH-01..15 | 15 | All Covered | `hooks/pages-guidance.py` (`touched`, `message`, `post_tool_use`, `after_compact`); `skills/init-docs/scripts/pages_jobs.py` (`ci_files`, `pages_jobs`); `skills/init-docs/scripts/docsify/init.py` (`write_ci`, `github_publish_job`, `gitlab_pages_job`, `pages_links`, `gitlab_namespace_site`, `profile_page`, `main`); `skills/init-docs/scripts/gitlab_pages.py`; `skills/init-docs/references/ci-integration.md`; `skills/init-docs/SKILL.md` (steps 3 and 9) |
| CHECK-01..04 | 4 | All Covered | `skills/init-docs/SKILL.md` (10. Preview and verify); `skills/init-docs/scripts/docsify/check-search.js`, `check-contrast.js` |
| MAINTAIN-01..03 | 3 | All Covered | `skills/init-docs/scripts/docsify/init.py` (`main`, `--force`); `skills/init-docs/SKILL.md` (When the hub needs changes later); `skills/docs/SKILL.md` (Check the engine's version before the work) |
| UPDATE-01..17 | 17 | All Covered | `skills/init-docs/scripts/docsify/update.py` (`main`, `recover_values`, `compare_template`, `classify`, `merge`, `stamp`, `engine_major`, `engine_moves`); `template_blocks.py` (`split_blocks`, `fetch_original`); `skills/update-docs/SKILL.md` (UPDATE-05's classification, UPDATE-06's choice, UPDATE-09 to UPDATE-12, UPDATE-14 to UPDATE-16 in A move to a newer docsify); `screenshots.py` (`routes`, `capture`, `regressions`, `compare_page`); `tests/test_update.py` (`UpdateFromDocsify4Test`, `EngineTest`); `tests/test_screenshots.py` |
| LINT-01..13 | 13 | All Covered | `skills/init-docs/scripts/pages_jobs.py` (`pages_jobs`); `skills/init-docs/scripts/docsify/update.py` (`find_issues`, `parse_sidebar`, `resolve`, `exists_exact`, `links`, `alert_markers`, `page_ids`, `slugify5`); `tests/test_update.py` (`FindingsTest`); `tests/test_pages_jobs.py` |

Requirements that SKILL.md carries (AUDIENCE, CONTENT, CHECK-01, CHECK-04,
PUBLISH-09, PUBLISH-10's README link, PUBLISH-12's confirmation,
PUBLISH-13, MAINTAIN-03, and UPDATE-05's classification, UPDATE-06's choice, UPDATE-09 to
UPDATE-12, and UPDATE-14 to UPDATE-16) are instructions to the model running the skill. No test exercises them; they're Covered by the instruction being
there.

## How to use this file

When you implement a new requirement, change the row's status and add an
evidence pointer. When an audit reveals drift, update the row to **Partial**
or **Contradicts** with a one-line note.

Evidence pointers are the file plus its enclosing symbol by default. To use a
different granularity, add `**Evidence pointers:** line` (or `anchor`, `file`,
`directory`) to the metadata block above.

## Audit history

### 2026-12-12 — Coverage refresh (spec-status)

STATUS.md updated: +2 IDs (PUBLISH-15, LINT-13), all Covered; plugin version 0.4.0 → 0.6.0. A spec-sync audit at 512f64d found SCAFFOLD-13, PUBLISH-03, MAINTAIN-01, UPDATE-05, and UPDATE-13 Partial; each was closed in the same change, so the ledger records them Covered.

### 2026-12-07: Engine moves go ahead

update-docs had been recommending sites stay on docsify 4 when the move looked
big. UPDATE-10 now applies the template's changes without waiting (findings'
fixes still wait), UPDATE-06 takes the template's side of a conflict in an
engine move, and UPDATE-14 to UPDATE-17 add the move itself: say what changes
and how it's validated, branch, screenshot before, write acceptance criteria,
then screenshot after and check each criterion, with `screenshots.py` doing the
shooting and pairing.

### 2026-12-01 — Coverage refresh (spec-status)

STATUS.md updated: +4 IDs (MAINTAIN-03, UPDATE-13, LINT-11, LINT-12), all Covered; plugin version 0.2.0 → 0.4.0.

### 2026-11-25: Linked section headings

Added LINT-10 (a sidebar entry written `[**X**](path)`), implemented alongside
the template's support for `**[X](path)**` section headings.

### 2026-11-25: Events against the suite contract

EVENTS-02 and EVENTS-03 reworded to cite bridge.ai WIRE and EMIT rather than
restate them. The `content.routed` declaration gained its `emitted_by`, and
`DeclaredPublishesTest` checks it against the skill. Coverage unchanged.

### 2026-11-16: Updating an existing hub

Added SCAFFOLD-16 (stamp the site with its template's version), SCAFFOLD-17 (a
page-contents rail in the template), and the UPDATE category for
`/masthead:update-docs`: bring an existing hub's template current while keeping
local edits; and the LINT category for the checks it runs on the sidebar and
pages against the engine reference's practices. SCAFFOLD-03 now names the new
skill in its refusal. All implemented alongside.

### 2026-11-13: Site URL shapes

PUBLISH-05 and PUBLISH-10 widened to print a GitLab namespace site's URL
(`<group>/<group>.<pages-domain>`), the one GitLab URL that follows from the
remote. Added PUBLISH-11 (say where a branch preview lands), PUBLISH-12 (flag a
profile repo), PUBLISH-13 (turn GitLab's unique domain off on the user's say),
and PUBLISH-14 (`gitlab_pages.py`), implemented alongside.

### 2026-11-12: Initial spec

Reverse-engineered 42 requirements from v0.1.0. Added SCAFFOLD-15 (ignore the
spec copy), PUBLISH-06 (a spec-only change redeploys on GitHub),
PUBLISH-07 to PUBLISH-09 (opt-in GitLab merge request previews), and
PUBLISH-10 (print no Pages URL that isn't certain), implemented alongside.
PUBLISH-05 narrowed from every GitHub host to the cases where the URL follows
from the remote.
