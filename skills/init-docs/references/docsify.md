# The docsify engine

What `/masthead:init-docs` does on docsify, and what to know when writing pages
for a docsify hub. Read this after picking docsify as the engine.

A docsify hub is a single `docs/index.html` that renders the markdown files
beside it in the browser. There is no build step: the deploy publishes `docs/`
as it is.

## What the scaffold gives every site

- The Dracula dark theme with its Alucard light variant, and a day/night toggle
  that remembers the reader's choice and follows `prefers-color-scheme` until
  they make one.
- Prism syntax highlighting for the languages the repo uses.
- A copy button on every code block: a clipboard glyph that turns into a green
  check, then back.
- GitHub-style annotations (`> [!NOTE]`, `> [!WARNING]`, and so on).
- Full-text search, indexed from the rendered text rather than the raw markdown.
- A page-contents rail beside each page on a wide screen, listing its headings
  and highlighting the one being read.
- A link back to the source repository on GitHub or GitLab.
- A CI workflow that publishes `docs/` to Pages, when the repo has no CI yet.

## The script

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/init-docs/scripts/docsify/init.py" [REPO_PATH] [flags]
```

`REPO_PATH` defaults to the current directory. The script checks that it's a
git repo, then scaffolds in place:

| Writes | When |
|--------|------|
| `docs/index.html` | Always, from `assets/docsify/index.html` with a handful of substitutions, stamped with the template it came from |
| `docs/_sidebar.md` | Only if missing: a `Home` entry, plus `Requirements` for a spec-driven repo |
| `docs/README.md` | Only if missing: a placeholder home page |
| a `docs` recipe in the justfile | Appended, or a new justfile; left alone if a `docs` recipe exists |
| a `docs/<spec>` line in `.gitignore` | Only for a spec-driven repo, and only when the copy isn't already ignored |
| `.github/workflows/deploy-docs.yml` or `.gitlab-ci.yml` | Only when the repo has no CI of its own |

It then prints a summary and a numbered list of follow-ups, which are the
judgment steps in SKILL.md.

| Flag | When |
|------|------|
| `--host github\|gitlab` and `--repo-url URL` | The remote isn't on GitHub or GitLab. Ask the user for the source URL and host first |
| `--name NAME` | The project name differs from the repo name |
| `--langs l1,l2,...` | Override the detected Prism language list |
| `--force` | Replace an existing `docs/index.html` with the current template |
| `--previews` | GitLab only: publish each branch to its own Pages preview under `preview-<branch-slug>/`. Needs Premium or Ultimate; see [CI integration](ci-integration.md#branch-previews) |

The script fails rather than guessing. It stops when:

- **Another tool already builds the site:** a `plugin.yml` with a `docs:` block
  (shipyard renders those), `mkdocs.yml`, a Docusaurus config, `docs/conf.py`
  (Sphinx), or `book.toml` (mdBook). Tell the user which one and stop.
- **`docs/index.html` already exists.** It may be a site generated earlier from
  an older template, a hand-made one, or one that loads a
  [shared loader](docsify-shared-loader.md). `/masthead:update-docs` brings it
  current and keeps its own edits (see [updating a site](#updating-a-site)).
  `--force` replaces it, which drops any changes made to it since.
- **The host can't be detected** and wasn't passed.

## The template

`assets/docsify/index.html` is the whole site, and the script copies it
verbatim. It substitutes only the project name, the repo URL, the host's accent
color and corner logo, the Prism language tags, and the Mermaid script tags.
Everything else ships as it is: the palettes, the `light-dark()` theming, the
toggle, the sidebar layout and resize handle, the copy button, and the
soft-wrap rules.

Copying a real file is the point. A version of this skill that regenerated the
template from prose each time dropped or mangled CSS rules without anyone
noticing. Edit the template file itself; never retype it.

### Blocks and the stamp

Marker comments (`/* masthead:block <name> */`, `<!-- masthead:block <name> -->`,
`// masthead:block <name>`) split the template into named blocks, one per
concern: the palettes, the copy button, the sidebar layout, each plugin. The
markers ship in every site, and the script stamps the site with the version of
masthead and a fingerprint of the template it used:

```html
<meta name="generator" content="masthead <semver>; template <fingerprint>">
```

To classify a site's blocks, `update.py` needs the template the site was made
from. An installed plugin is a plain copy, not a git checkout, so it fetches
that template from the release tag the stamp names
(`raw.githubusercontent.com/chris-peterson/masthead/v<semver>/…`) and uses it
only when its fingerprint matches the stamp's. When it can't (no network, no
such tag, or a different template at the tag, as on a site made from an
unreleased checkout), it reports one whole-file diff with a note naming the
cause, never blocks classified against the wrong original.
`MASTHEAD_TEMPLATE_SOURCE` points the fetch at a mirror. Keep the markers when
editing the template, and give a new concern its own block rather than growing
a neighbor's.

[The template notes](docsify-template.md) record why each rule exists. Read them
before changing a generated site's styles: every rule there fixes a bug that
has happened before. The constraints in short: WCAG 2.1 AA contrast on every
pairing, `light-dark()` for every themed value, and semantic color names only.

### A defect in a generated site is a template defect until shown otherwise

Every generated site inherits every decision in the template, so a theme bug in
one is rarely that site's own. Two signals point upstream, and both are cheap to
check before editing the target repo:

- **The user says it keeps happening.** "As usual, the new site has sidebar
  issues" is a diagnosis: the defect shows up in sites nobody wrote by hand.
- **A second generated site has it too.** Two copies that have drifted apart
  since they were made and still share the symptom settle the question.

When the defect is in the template, fix the site and open an issue against
masthead, so the fix isn't worked out again by hand in each repo.

**The fix may already be in the template.** A site keeps the template as it was
on the day it was made. Before working out new colors for an older site, diff
its palette block and element rules against the current template. On one older
site, six contrast failures were all already fixed upstream.

**Comments that contradict each other point at the template.** One version of
it set `--sidebar-padding: 0` with a reason in one place and, a few hundred
lines later, warned that zeroing it broke the search input and the nav
indentation. When the template argues with itself, fix the template.

## Writing links

The template sets `relativePath: true`, so a relative link resolves against the
current page, the way a repo checkout and the forge's own markdown view resolve
it. One relative link then works in all three places.

- **docsify's own default is `relativePath: false`**, which resolves relative
  links from the site root. On a site that leaves it unset, a sibling link
  `[setup](setup)` on `/guides/` goes to `#/setup` and 404s, while the
  sidebar's absolute links to the same page work. When adopting an existing
  site, either set the flag or make every link absolute. A mix is what breaks.
- **Images don't follow the flag.** docsify always resolves an image against the
  page's own directory, so `![…](diagram.png)` beside the page is correct under
  either setting.

### Pages rendered from somewhere else

If a build renders sources into `docs/` (say `guides/setup.md` to
`docs/setup.md`), the page moves, and a link the source wrote correctly as
`../images/x.png` now points one level too far. No `relativePath` value fixes
that. Have the build record each source's published path and rewrite links to
match, and check that every linked file is published at all.

### Match file names case-exactly

macOS and Windows resolve `SPEC.md` when asked for `spec.md`; GitHub Pages and
GitLab Pages don't. A link checker that asks the local filesystem can't see the
one bug class that only shows up on the host. Compare names case-exactly in the
checker itself.

### Heading ids

A `?id=` link (`[setup](guide.md?id=install)`, a sidebar entry, a link someone
shared) lands on the heading whose id matches. docsify 5 makes the id from the
heading's markdown: link syntax becomes its text, emoji and punctuation go,
uppercase A–Z goes lowercase, and each space becomes a dash. A repeated heading
gets `-1`, `-2`, and so on.

docsify 4 made it from the rendered HTML, and collapsed runs of dashes, so a
heading with `&`, an apostrophe, an emoji, or ` - ` has a different id on each:

| Heading | docsify 4 | docsify 5 |
|---------|-----------|-----------|
| `Build & deploy` | `build-amp-deploy` | `build--deploy` |
| `Plan - then build` | `plan-then-build` | `plan---then-build` |
| `What's new?` | `what39s-new` | `whats-new` |

A link to the old id stops scrolling to its section once a site moves to 5,
wherever the link lives. `update.py` reports each such link inside the site
(`LINT-12`). To keep the old id for links outside it, pin it on the heading
with docsify's `:id=` option ([heading IDs](https://docsify.js.org/#/helpers?id=heading-ids)):

```markdown
## Build & deploy :id=build-amp-deploy
```

The slug rules came in through docsify
[#2581](https://github.com/docsifyjs/docsify/pull/2581),
[#2597](https://github.com/docsifyjs/docsify/pull/2597), and
[#2697](https://github.com/docsifyjs/docsify/pull/2697).

## Structure pages as headings

Headings are the only page content docsify turns into navigation. Each `##` and
`###` gets a `?id=` share link, a row in the page-contents rail, its own search
entry, and a sidebar sub-entry where `subMaxLevel` reaches it. A table row, a
list item, or a bold lead-in gets none of those.

When a page lists things a reader will jump between or link to (commands,
options, FAQ entries), give each one a heading with its detail beneath:

````markdown
<!-- Invisible to the rail, search, and share links -->
| Command | What it does |
|---------|--------------|
| `foo sync` | Pulls the latest config |
| `foo prune` | Removes stale entries |

<!-- Each item navigable -->
## `foo sync`

Pulls the latest config.

## `foo prune`

Removes stale entries.
````

A table still earns its place for comparisons read across a row, and as a
summary above the headings with each first cell linking to its heading.

A heading whose text is itself a link (the usual catalog entry) and pages that
repeat the same sub-heading under each item both need care; see
[the recipes](docsify-recipes.md).

## Sidebar structure

The script seeds a minimal sidebar. Building it out is judgment, and it lists
only hub pages (SKILL.md, step 4).

### Pick one form per level: `**Section**` or `[Section](path)`

The two render as different kinds of thing, so mixing them at one level reads
as a distinction even when none was meant.

| Markdown | Renders as | Expands |
|----------|------------|---------|
| `- **Section**` | Uppercase label with a rule under it | No |
| `- [Section](/path.md)` with children | A folder link with a chevron | Yes |
| `- [Page](/path.md)` with no children | A leaf link | n/a |

The one mix that works: `**Section**` for groups shown inline, plus a top-level
`[Section](/section/)` with no children for a section whose contents live on
its own index page.

### Give every entry its own href

When a parent link has children, every entry needs a distinct href, or docsify
merges them into one item and draws a stray chevron on a leaf:

```markdown
- [Access](/users.md)
  - [Users](/users.md#users)
  - [Request access](https://example.com/request)
```

The template sets `subMaxLevel: 0`, so docsify doesn't add the page's own H1 as
a phantom child of its sidebar entry. A page's headings belong in the
page-contents rail, not the sidebar.

### Long lists get an index page

For a section with too many children to show inline, give it
`docs/section/README.md` and one top-level `[Section](/section/)` link with no
children. Pointing a section at `/?id=foo` instead makes it expand on every
visit to the home page, since it shares the home route's path.

### A linked section heading

To make a section heading open a page, put the link inside the bold:

```markdown
- **[Guides](/guides/)**
  - [Install](/guides/install.md)
- **[Changelog](/changelog.md)**
```

With items under it, it looks like any `**Section**` label and takes the link
colors on hover and while its page is open. With none, it renders as a bold page
link, without the label's rule or uppercase. Either way the page title and the
link's tooltip keep the case you wrote. The other order, `[**X**](path)`, is a
bold link, not a heading (`LINT-10`).

docsify renders a heading with items as a sidebar group, and the items always
show: the template doesn't make groups collapsible.

## Spec-driven repos

Some repos keep a `SPEC.md` at the root, a numbered requirements list that spec
tools (such as sextant's) read from there. The script detects `SPEC.md`,
`spec.md`, or `SPECIFICATION.md`, adds `- [Requirements](/<file>)` as the last
sidebar entry, and adds a copy step to the justfile recipe and the CI it writes.
The spec stays at the root and the deploy copies it into `docs/` at build time;
the script ignores that copy in `.gitignore`, and the GitHub workflow it writes
triggers on a change to the spec as well as to `docs/`. If you wire the deploy
into existing CI by hand, add the copy step and the spec's path there too.

## Annotations

docsify renders GitHub's five alerts itself
([callouts](https://docsify.js.org/#/helpers?id=callouts), the same syntax as
[GitHub's alerts](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#alerts)),
and the template titles and colors them for both themes:

```markdown
> [!NOTE]
> Informational callout

> [!TIP]
> Helpful advice

> [!IMPORTANT]
> Key information

> [!WARNING]
> Something to watch out for

> [!CAUTION]
> A dangerous action or consequence
```

`WARNING` and `CAUTION` are where a hub records what to watch out for. The
`[!NOTE|label:…]` options docsify-plugin-flexible-alerts took on docsify 4 don't
parse in docsify 5, which shows the whole thing as a plain quote (`LINT-11`).

### A type of the site's own

docsify 5 draws a box for any `> [!WORD]`, not only the five, but the template
titles and colors only the five, so another type comes out as an untitled box
(`LINT-11`). Before adding one, check where the page is read: GitHub and GitLab
render only the five, and show any other marker as literal text in a plain quote.
For a page read on the forge too, use one of the five with a bold lead instead:

```markdown
> [!WARNING]
> **Deprecated:** `widget build` still works, and runs `widget run`.
```

A type for the site alone takes three pieces. Say a hub marks commands on their
way out:

1. **A title**, in `window.$docsify` in the `config` block. The `callouts`
   plugin titles any type listed there, and `update.py` stops reporting it:

   ```js
   calloutTitles: { deprecated: 'Deprecated' },
   ```

2. **A color and an icon**, in a block of the site's own inside the `<style>`,
   which an update keeps. Take the color from the palette's tokens, so it holds
   in both themes, and draw the icon black on transparent: the title masks it
   and paints it in the color. Without these, the title is the text color and
   its icon a plain ring.

   ```css
   /* masthead:block site-callouts */
   .markdown-section .callout.deprecated {
     --alert-color: var(--alert-warning-color);
     --callout-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='4' width='18' height='4' rx='1'/%3E%3Cpath d='M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8M10 12h4'/%3E%3C/svg%3E");
   }
   ```

3. **The marker**, on the page, in any letter case:

   ```markdown
   > [!DEPRECATED]
   > `widget build` still works, and runs `widget run`.
   ```

`scripts/docsify/check-contrast.js` measures each type in `calloutTitles`
alongside the five.

## Embedding source files

docsify can embed and highlight a file from the repo:

```markdown
[example.py](../examples/example.py ':include :type=code python')
```

The path is relative to the current page, and the file has to be published
under `docs/` for the deployed site to reach it.

## Mermaid

The script keeps the Mermaid CDN only when a tracked `.md` file has a
` ```mermaid ` block. To call out a node, write `class <node> highlight` and let
the template color it in both themes. A `style <node> fill:<hex>` line has one
color for both themes and leaves dark-mode labels unreadable on it.

## Verifying the site

A docsify 404 is not an HTTP 404: the router renders its own not-found page
inside a page that returned 200, so a status-code sweep calls every dead link
healthy. `curl` proves a file exists; only driving the router in a browser
proves a link resolves.

Two checks ship with the engine. Each is one async function: pass the file's
contents to Playwright's `browser_evaluate` (or `page.evaluate()`) on any page
of the served site. Each is clean when its `problems` list is empty.

- **`scripts/docsify/check-search.js`** searches for every heading on every
  sidebar page and reports results showing raw markup, results linking to ids
  that don't exist, and headings search can't find. Run it after changing
  search config or a page that uses raw HTML; a few hand-typed queries miss
  what it finds.
- **`scripts/docsify/check-contrast.js`** visits every sidebar page in both
  themes and reports text below WCAG AA, Mermaid labels against their fills,
  and controls under 3:1. Run it after changing the template's colors or any
  rule with a broad selector. Reading the CSS misses plugin-injected colors.

A third script shows what a change did to every page:

- **`scripts/docsify/screenshots.py`** serves the site and shoots every
  sidebar page in both themes, plus the home page at phone width, recording
  each page's script errors, failed requests, and docsify not-found pages. Run
  it before a template update or an engine move and again after, with
  `--before` pointing at the first run: it writes `compare.html`, each shot
  beside its before, and exits 1 when a page has a problem it didn't have
  before. It needs `uv` and the network
  (`uv run -q --with playwright==1.65.2 python3 screenshots.py docs --out <dir>`).

Serve the site with a cache-busting query (`/?v=<n>#/`): a browser holding the
old `index.html` checks the old CSS.

Don't bind `/` or any other bare key to focus search. Browsers and extensions
use those keys, and the search box is always visible.

## Updating a site

`scripts/docsify/update.py` is the script behind `/masthead:update-docs`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/init-docs/scripts/docsify/update.py" [REPO_PATH] [flags]
```

| Flag | When |
|------|------|
| `--diff` | Print the diff for each upstream change, not only for conflicts |
| `--json` | Print the report as JSON |
| `--check` | Exit 1 while the template has moved on or any finding is open, for CI |
| `--apply` | Write the merged template and re-stamp the site |
| `--resolve <block>=site\|template` | With `--apply`: which side a conflicting block keeps (`all=…` for every one) |
| `--adopt` | With `--apply` on an unstamped site: replace `docs/index.html` with the current template, rendered with the site's values |
| `--docs DIR` | The site lives somewhere other than `docs/` |

On a stamped site, it renders the stamped template and the current one with
the site's own values and compares the three block by block: a block only the
template changed is an upstream change, a block only the site changed is a
local edit, and a block both changed is a conflict. Without a recognized stamp
it prints one diff, unclassified.

The report names the docsify version the site loads. A site on an older major
version than the template (a docsify 4 site, made before the template moved to
docsify 5) gets an `Engine:` line saying the update moves it, and a list of the
blocks the site keeps through the move, each written against the old version.
[update-docs](../../update-docs/SKILL.md) makes that move rather than advising
against it, validated by before-and-after screenshots and acceptance criteria
written for the site, and docsify's own
[upgrade guide](https://docsify.js.org/#/v5-upgrade) covers a site masthead
didn't make.

Its findings, each tied to a section of this page:

| Rule | Reports |
|------|---------|
| `LINT-02` | A sidebar level that mixes `**Section**` labels with linked sections |
| `LINT-03` | Sibling sidebar entries under a linked parent that share an href |
| `LINT-04` | A sidebar section linking to the home route with `?id=` |
| `LINT-05` | A sidebar entry or page link whose target is missing, outside `docs/`, or differs in letter case |
| `LINT-06` | A relative link on a subdirectory page of a site without `relativePath: true` |
| `LINT-07` | `subMaxLevel` above 0 |
| `LINT-08` | A page no sidebar entry reaches, directly or through the pages it links |
| `LINT-09` | No `docs/favicon.svg` |
| `LINT-10` | A sidebar entry written `[**X**](path)`, a bold link, where a heading `**[X](path)**` was meant |
| `LINT-11` | An alert docsify 5 won't render as written: flexible-alerts' `\|option` syntax (a plain quote), or a type outside GitHub's five the site doesn't title in `calloutTitles` (an untitled box) |
| `LINT-12` | A `?id=` link to an id no heading on its page has under docsify 5 |

## More

- [Template notes](docsify-template.md): why each CSS rule and constraint exists.
- [Recipes](docsify-recipes.md): small JS patterns to add when a site needs them.
- [Shared loader](docsify-shared-loader.md): several sites sharing one loader.
- [CI integration](ci-integration.md): adding the deploy to an existing pipeline.
- [Data-driven sites](data-driven-sites.md): pages generated from data.
