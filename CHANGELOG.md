# Changelog

## Unreleased

### Added

- **A warning when a GitLab Pages job can publish a branch over your live site.** A `pages` job that any branch can run, with no `pages.path_prefix`, replaces what every reader sees when someone runs it on a feature branch. `/masthead:update-docs` now reports such a job (`LINT-13`), and `--check` fails on it. When an agent reads or edits a pipeline with a Pages job, masthead gives it the branch-preview guidance and names the risky job, once per session.
- **Clearer reports for older and hand-made sites.** `/masthead:update-docs` says when a site carries no stamp, and on an unstamped docsify 4 site it lists the blocks that differ from the template, so you know what to check after the move.

- **A recipe for an interactive chart page.** The docsify recipes cover what a live chart runs into on a hub that the prose pages don't: canvas colors that come out black under the template's `light-dark()` tokens, filters kept in the route's query when docsify ignores query-only changes, a filtered chart that redraws dimmed, and a page that needs to be wider than the content column and to stop its animation when the reader leaves.

### Changed

- **`/masthead:init-docs` and `/masthead:update-docs` stay in the conversation.** Both stop to ask you things, so they no longer offer **Run in background**, where no one could answer.
- **`/masthead:init-docs` prints the GitHub job to add when a workflow already exists**, as it already did for GitLab. It also reminds you to link the spec when your sidebar was already there, and `--force` on an existing site replaces only `docs/index.html`, leaving your CI, preview recipe, and `.gitignore` alone.

## 0.6.0

### Changed

- **`/masthead:update-docs` moves a docsify 4 hub to docsify 5 instead of advising you to stay.** It says what the move changes, works on its own branch, screenshots every sidebar page in both themes before and after, and checks the result against acceptance criteria it writes for your site's customizations.
- **`/masthead:update-docs` applies the template's changes without waiting for approval.** Fixes to your own pages still wait for you.

### Fixed

- **Page-contents rail rows no longer wrap.** The rail widens to fit its longest heading, up to 320px, and a heading longer than that is cut off with an ellipsis and shows its full text on hover.

## 0.5.0

### Changed

- **New hubs run docsify 5.** The template uses docsify's own theme, callouts, and sidebar groups instead of three plugins last released in 2022, and the Dracula/Alucard palette carries over. `/masthead:update-docs` moves an existing hub: it says when the move happens, lists the site's own blocks to port, and flags alerts docsify 5 won't render (`LINT-11`) and `?id=` links to headings whose id changes (`LINT-12`). `/masthead:docs` checks which docsify a hub loads before working on it.
- **`/masthead:update-docs` fetches a site's original template from its release tag.** It needs the network to sort a site's changes from the template's. Offline, it falls back to a single diff, and a note says why.

### Fixed

- **The copy button has an accessible name and a visible focus ring**, and now uses docsify-copy-code 3.
- **Toggling the theme redraws diagrams** in the new theme instead of leaving them in the old one.
- **flexible-alerts loads at a pinned major version**, so a breaking release can no longer reach every site unannounced.

## 0.4.0

### Breaking

- **`/masthead:bootstrap` is now `/masthead:init-docs`**, pairing it with `/masthead:update-docs`. Invoke `/masthead:init-docs` where you used `/masthead:bootstrap`, and call the docsify script as `init.py` where you ran `bootstrap.py`.

### Added

- **`/masthead:docs` loads what masthead knows about your hub's docs engine.** Reach for it (typing `/docs` finds it) when working on a hub: writing pages and navigation that render, fixing the theme, adding a recipe, or tracing a defect back to the template. It finds the engine from the site's files, and hands standing up or updating a hub to the skills that do it.

### Fixed

- **A sidebar section heading can be a link.** `**[Section](/path)**` now lines up with every other entry instead of starting 16px further in, takes the link colors on hover and while its page is open, and with no items under it renders as a bold page link rather than an empty section. The page title and the link's tooltip keep the case you wrote, where they used to come out in the label's uppercase. `/masthead:update-docs` carries the fix into existing hubs, and flags `[**Section**](/path)`, which renders as a bold link rather than a heading (`LINT-10`).
- **The suite's events page names where `content.routed` comes from.** The declaration now points at `/masthead:init-docs` and says `/masthead:update-docs` sends it too, and a test fails if the skill stops announcing the key it declares.

## 0.3.0

### Added

- **`/masthead:update-docs` brings an existing hub up to date.** It carries the template's fixes and features into a site made earlier while keeping the edits made to the site since, and asks when both changed the same part. It also checks the sidebar and pages for the problems that break docsify sites: mixed sidebar forms, entries that share an href, sections on the home route, links that 404 on the host (including letter-case mismatches), relative links without `relativePath`, headings pushed into the sidebar, pages nothing links to, and a missing favicon. Each finding comes with the fix and the reasoning behind it, and nothing changes until you approve it.
- **A page-contents rail.** On a wide screen, each page lists its headings in a column on the right and highlights the one you're reading. Turn it off with `pageToc: false`.
- **Sites are stamped with the template they came from**, so the next update can tell the template's changes from the site's own.

### Changed

- **Bootstrap points at `/masthead:update-docs`** when `docs/index.html` already exists, instead of asking you to diff the template by hand.

## 0.2.0

### Added

- **GitLab branch previews.** With `--previews`, each branch's docs publish beside the live site under `preview-<branch-slug>/`, linked from the branch's merge request, and expire after a week. Needs GitLab Premium or Ultimate.
- **Site URLs for more repo shapes.** Bootstrap now prints the URL of a GitLab namespace site (`<group>/<group>.<pages-domain>`), says where a branch preview lands, and warns when the repo is a profile repo (`<owner>/<owner>`, `gitlab-profile`) whose README is a public profile.
- **`gitlab_pages.py` reads and sets a GitLab project's Pages domain.** `status` prints the site URL, whether the unique domain is on, and every deployment; `unique-domain off` serves the site at the predictable namespace URL instead of `<project>-<hash>.<pages-domain>`.

### Fixed

- **A change to only the spec now republishes the GitHub site.** The spec is copied into the site at build time, and the workflow didn't trigger on it.
- **No more guessed Pages URLs.** On GitHub Enterprise and GitLab project sites, bootstrap no longer prints a github.io URL or github.com settings link; it says where to read the real URL after the first deploy.

## 0.1.0

### Added

- **`/masthead:bootstrap` stands up a documentation hub for a repo.** On docsify, the one engine so far, it writes a site with a light and dark theme, search, syntax highlighting, and a copy button on every code block, plus a home page, a sidebar, and a `just docs` recipe to preview it. When the repo has no CI yet, it adds a workflow that publishes the site to GitHub Pages or GitLab Pages on every push; when it has CI, it shows you the job to add.
- **The hub holds pages for people who use the project.** Bootstrap goes through the docs the repo already has and asks of each one whether someone with no checkout could act on it. Build steps, release checklists, and agent instructions stay out, and you're told where each one belongs.
- **Turned-away pages are announced** as `content.routed`, so another plugin, such as cleat, can offer to put them where maintainers or agents will find them.
- **Bootstrap won't overwrite a site that already exists.** It stops when the repo's docs are built by another tool (MkDocs, Docusaurus, Sphinx, mdBook, or shipyard) or when `docs/index.html` is already there, and tells you what it found.
