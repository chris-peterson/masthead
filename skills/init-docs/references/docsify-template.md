# The docsify template, and why it's built this way

The canonical site is **`assets/docsify/index.html`**, a real file rather than a fenced copy. `scripts/docsify/init.py` copies it verbatim and substitutes a handful of placeholders. Edit `assets/docsify/index.html` directly; never regenerate it by paraphrase.

This document is the consolidated record of **why** each non-obvious rule exists, so an edit doesn't regress a fix that has bitten before. The same warnings live as inline comments in the file; this page is the index you read before touching the styles.

## What the script substitutes

Everything else in the template ships as-is. `init.py` fills only these:

| Placeholder | Filled with | Source |
|-------------|-------------|--------|
| `{{GENERATOR}}` | The stamp: `masthead <semver>; template <fingerprint>` | the plugin's version and `template_blocks.py` |
| `{{PROJECT_NAME}}` | Project name (also `<title>`, meta description, sidebar `name`) | `--name`, else repo directory basename |
| `{{REPO_URL}}` | Source repo URL, normalized to `https://…` (no `.git`) | git remote `origin`, or `--repo-url` |
| `{{TITLEBAR_ACCENT_START}}` | Accent gradient start: purple (GitHub) or orange (GitLab); mid/end stay cyan/pink | detected host |
| `{{GITLAB_CORNER_CSS}}` | GitLab logo corner override, or empty for GitHub | detected host |
| `{{PRISM_PLUGINS}}` | One `<script>` per detected language | tracked file extensions + `--langs` |
| `{{MERMAID_SCRIPTS}}` | Mermaid CDN + init line, or empty if no Mermaid is used | ` ```mermaid ` blocks in `.md` files |

`nameLink` is **not** a placeholder; it's hardcoded to `'#/'`. A hash-only link preserves the pathname under Pages subpath hosting; path-anchored values (`'/'`, `'/<repo>/'`) break on at least one of local preview, Pages, or a site served under a shared loader.

### Prism plugin format

Each language becomes one tag, after the search and copy-code plugins:

```html
<script src="https://cdn.jsdelivr.net/npm/prismjs@1/components/prism-bash.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/prismjs@1/components/prism-yaml.min.js"></script>
```

`bash` and `yaml` are always included; `json` is highlighted by Prism core and needs no plugin. The full extension→language map lives in `init.py` (`EXT_TO_PRISM`).

## docsify 5, and what it replaced

The template loads docsify 5 (`docsify@5/dist/…`) and its core theme
(`dist/themes/core.min.css`), and not the theme's dark add-on: the template's
`light-dark()` tokens carry both modes, and the add-on hardcodes dark values
that wouldn't follow the toggle. The core theme derives its grays and tints from
three variables, `--color-bg`, `--color-text`, and `--theme-color`, so the
palette reaches most of the page through those; the `semantic-tokens` block sets
the rest of the theme's variables it uses by the theme's own names
(`--sidebar-link-color`, `--codeblock-bg`, `--form-element-*`).

Three plugins a docsify 4 site loaded are gone, because docsify 5 does their
job itself. For the upstream view of the same move, see docsify's
[upgrade guide](https://docsify.js.org/#/v5-upgrade) and
[v5.0.0 release notes](https://github.com/docsifyjs/docsify/releases/tag/v5.0.0);
the theme's variables are in [Themes](https://docsify.js.org/#/themes?id=customization).

| docsify 4 site | docsify 5 template |
|----------------|--------------------|
| `docsify-themeable` (`theme-simple-dark`) | the [core theme](https://docsify.js.org/#/themes?id=core-theme) ([#2469](https://github.com/docsifyjs/docsify/pull/2469)) |
| `docsify-plugin-flexible-alerts` | docsify's [callouts](https://docsify.js.org/#/helpers?id=callouts) ([#2487](https://github.com/docsifyjs/docsify/pull/2487)), titled by the `callouts` plugin ([below](#callouts)) |
| `docsify-sidebar-collapse` and `sidebarDisplayLevel` | docsify's [sidebar groups](https://docsify.js.org/#/themes?id=sidebar-groups): a `**Section**` with entries under it renders as `li.group`, its label a `<p>`. They don't collapse unless [`collapsibleSidebarGroups`](https://docsify.js.org/#/configuration?id=collapsiblesidebargroups) is set, and the template leaves it off |

docsify 5 also moved to a current `marked`, whose renderer methods take the
token rather than its fields ([marked v13](https://github.com/markedjs/marked/releases/tag/v13.0.0), "Send token objects to renderers"). The `config` block's mermaid renderer is
`code(token)` and reads `token.lang` and `token.text`; a site's own renderer
written as `code(code, lang)` silently stops matching anything.

## Blocks

`masthead:block` marker comments divide the file into named blocks, which
`update.py` compares one at a time against the template a site was made from.
Keep each marker on its own line, keep the names unique, and start a new block
for a new concern ([why](docsify.md#blocks-and-the-stamp)).

## Page-contents rail

The `pageToc` plugin (block `page-toc`, styles in `page-toc-style`) lists the
current page's h2 to h4 in a fixed column on the right, from 1280px up. Each
choice in it fixes something a plugin got wrong on a real site
([the recipe](docsify-recipes.md#build-the-page-contents-rail-from-ids-not-from-heading-html)):

- **Rows come from each heading's id and text**, never its HTML, so a heading
  whose text is a link doesn't put that outbound link in the rail.
- **Rows indent by nesting, not by tag level**, so an h4 straight under an h2
  sits one step in.
- **The highlighted row is the last heading whose top has passed the top of the
  window.** Highlighting the next heading in the top quarter jumps ahead on a
  page of short sections.
- **The rail scrolls itself to keep the highlighted row in view**, never the
  page.
- **`main > .content` gets right padding while the rail shows**
  (`body.has-page-toc`), so the column never covers text. The `main >` matters:
  a search result's snippet is a `p.content` too, and a bare `.content` rule
  squeezed every snippet to a word per line. A page with fewer than two headings gets no
  rail and no padding.
- **A row never wraps.** Headings named like identifiers
  (`acme-widget-platform-admin`) broke at every hyphen in a fixed 220px column,
  so the plugin measures the rows and widens the rail to the widest one, from
  `--page-toc-width` up to `--page-toc-max-width` (320px). A row wider than
  that ends in an ellipsis and carries its full text as a `title`. The width is
  set on `body` as `--page-toc-width`, so the content's padding follows it, and
  re-measured on resize and once fonts load.
- **The rail's top padding clears the 80px source-link corner.**

A site turns it off with `pageToc: false` in `window.$docsify`. A page that
renders headings after load (a data-driven catalog) dispatches
`masthead:content-changed` on `document` to rebuild it.

## UI control placement

Each control has a dedicated, non-overlapping home.

### Top-right corner: source link only

The top-right corner belongs exclusively to docsify's built-in `repo:` corner widget. Do not place other controls here.

- **GitHub**: no extra CSS; the built-in octocat renders from `repo:`.
- **GitLab**: `{{GITLAB_CORNER_CSS}}` swaps the octocat for the GitLab logo:

```css
.github-corner svg { display: none; }
.github-corner {
  position: fixed; top: 0; right: 0;
  width: 80px; height: 80px; z-index: 10;
  background: url('https://about.gitlab.com/images/press/gitlab-logo-500-rgb.svg') no-repeat center center;
  background-size: 56px 56px;
}
```

### Sidebar: sticky header with toggle and search

The sidebar header is restructured on `hook.ready` into a sticky container: the app name/logo (pulled from `.app-name-link`), the theme toggle pill (both sun and moon icons with a sliding indicator), and the search bar. The nav below scrolls independently. Search is focused by clicking it. The page binds no keyboard shortcuts: bare keys and browser chords alike (`/`, `Cmd+F`/`Ctrl+F`, `Cmd+K`) belong to the browser and to the reader's extensions, and a page that captures one takes away find-in-page or a plugin the reader relies on. docsify 5 binds `\` to the sidebar and its search binds `/` and `Cmd+K`/`Ctrl+K` by default ([#2279](https://github.com/docsifyjs/docsify/pull/2279)); [`keyBindings: false`](https://docsify.js.org/#/configuration?id=keybindings) in the config turns them all off.

### Gradient accent

A 2px gradient line along the sidebar's right edge is the site's visual signature, built from `--titlebar-accent-start/mid/end`.

## Sidebar layout constraints to preserve

Every rule below fixes a specific bug. If a project's site doesn't match, copy the whole sidebar block; partial patches have compounding failure modes.

1. **`overflow: hidden` on `.sidebar` with a `box-shadow` inset right-border**: not `border-right` (consumes layout width), not `::after` + `overflow: visible` (breaks resize-handle hit-testing).
2. **The theme's insets go, and every gutter is set where it applies.** The core theme indents the nav with margins (`.sidebar-nav > *` and `> ul > *` at 20px, nested lists at `0.85em`) and spaces entries with `--sidebar-link-spacing`. The template zeroes those and pads the links and labels instead, so the nav's scrollbar sits flush at the edge and a link's whole row is its hit area.
3. **Resize handle at `right: 0; width: 4px`** (not a straddle that needs `overflow: visible`). 4px is narrower than any OS scrollbar, so the scrollbar track stays clickable.
4. **Use mouse events, not pointer events, for drag**: simpler, no pointer-capture weirdness. Disable `sidebar.style.transition` during drag, restore on mouseup.
5. **Double-click handle → auto-fit** (measure `scrollWidth` with `white-space: nowrap`, clamp to `[200, viewport/2]`, write `--sidebar-width`).
6. **Theme toggle right-anchored via `margin-left: auto`** on the pill, not via flex `justify-content` (survives plugin-wrapped app-name nodes).
7. **`overflow-wrap: anywhere` + `word-break: break-word` on `.sidebar-nav a`**: long monospace labels wrap instead of forcing horizontal scroll.
8. **One 16px gutter for every entry.** Page links, external links, `**Section**` labels (`li.group > p`), and linked headings (`li > strong > a`) all start at 16px, the line the header icon and the search magnifier sit on. A label is small capitals over a rule, the look a docsify 4 site had. The template doesn't set a `sidebar-chevron-*` class on `body`, so no entry gets the theme's expand chevron, which made leaves look expandable.
9. **Color the app name explicitly** with `--sidebar-name-color` on `.sidebar .sidebar-header-row .app-name-link`. The header is rebuilt on `hook.ready`, which moves the link out of the `.sidebar .app-name` the theme colors, and the theme's `.sidebar a[href]` would color it as a nav link; the `.sidebar` prefix outranks that. The light value is darkened like the syntax tokens, since plain `--alucard-pink` is 4.23:1 on the sidebar fill.
10. **The show/hide strip only on narrow screens.** docsify 5's `.sidebar-toggle` is a strip along the sidebar's edge rather than a button over the content. From 768px the sidebar always shows, so the template hides the strip there; below it, the strip is how a reader opens the sidebar, and it covers nothing.
11. **The favicon is the sidebar logo.** `hook.ready` puts an `<img class="app-name-icon">` before the app name, its `src` read from the page's `<link rel="icon">`, so `docs/favicon.svg` is the only file to design. The name sits in `.app-name-text` beside a 32px icon and wraps at its spaces rather than truncating or pushing the toggle off the row, so a two-word name reads as a lockup at the default sidebar width. A word wider than the column ellipsizes (`overflow: hidden; text-overflow: ellipsis`, no `nowrap`): at the 200px minimum the name column is about 55px, and `overflow-wrap: break-word` there splits "Machine Images" into four lines mid-word.
12. **One gutter on each side of the header.** The icon and the nav text start at 16px. The toggle's right edge sits 12px from the sidebar edge, and so do both edges of the search field, which is a rounded input inset in the header (its own focus ring, colored through the theme's `--form-element-*` variables) rather than a full-width band. One hairline under the header separates it from the nav.
13. **The search field is the plugin's, with the template's magnifier and results.** The plugin draws no magnifier, so an `.input-wrap::before` mask (`--icon-search`) draws one in `--search-icon-color`. Its clear button sits inside the input's right edge on its own; its `/` and `⌃K` hints are hidden, since `keyBindings: false` turns those shortcuts off (see the sidebar header, above). Its rule that hides the rest of the sidebar behind a results list (`.search:has(…) ~ *`) only reaches the search's siblings, and the chrome plugin has moved the search into the header, so the template hides `.sidebar-nav` itself while results show and lets the header scroll in its place. In dark mode `--dracula-comment` is 1.9:1 on the `--dracula-current` input, so the placeholder, icon, and border use a 50% mix toward white (4.65:1).

## Visual polish baked into the template

These ship in `assets/docsify/index.html` and are what set the site apart from a default docsify install. Listed so an edit knows what's intentional:

1. **Theme toggle pill**: both sun and moon icons always visible side-by-side; a sliding indicator (`cubic-bezier(0.4, 0, 0.2, 1)`) marks the active theme, so the user sees what they're switching *to*.
2. **Gradient accent line**: 2px line from `--titlebar-accent-start/mid/end`, opacity up on hover.
3. **Hover micro-interactions**: links/icons transition color/opacity, not just cursor. Nav items hold their position: a hover that changes padding reflows the label and can rewrap a long one, shifting every row below it.
4. **Sticky sidebar header**: logo, toggle, and search stay fixed while the nav scrolls, so search never scrolls out of view on long sidebars.

For data-driven sites that add their own grids, prefer **container-width-aware grids** (`grid-template-columns: repeat(auto-fit, minmax(<min>, 1fr))`) over fixed media-query breakpoints: with a ~280px sidebar the article column lands near ~870px on a 1200px viewport, so a `@media (min-width: 900px)` breakpoint never fires and the grid stays single-column even on a wide monitor.

## Dates and in-page chart links

- **A date in a `<time>` stays on one line.** Browsers break an ISO date after its hyphens (`2026-` / `07-` / `10`) once a wide neighbor, usually unbreakable inline code, squeezes its column. Wrap a table's dates in `<time>` and `.markdown-section time { white-space: nowrap; }` holds each one together.
- **`svgLinks` makes a link inside an SVG scroll to its `?id=` target.** docsify scrolls on a same-page `?id=` link only when its click handler counted the click as a link navigation, and it reads the link's `href` as a string. An SVG link's `href` is an `SVGAnimatedString`, so the check throws and the click never counts: a chart row linking to its table entry would change the URL and leave the page where it was. `mermaidLinks` does the same for a mermaid `click` link, by replaying the click on an HTML link. The plugin handles that one case and leaves `target="_blank"` links to the browser. Charts drawn by the industry-trends skill rely on it.

## Multi-line content soft-wraps (copy-safe)

docsify's core theme sets `white-space: pre` on a code block and `inherit` on its inner `<code>`, so a long line scrolls sideways out of view. The template sets `white-space: pre-wrap !important` on **both** `.markdown-section pre` and `.markdown-section pre > code`, since a site's own CSS may set either. `pre-wrap` soft-wraps long lines at whitespace, so a command (a marketplace `add` URL is the usual victim) stays fully visible rather than scrolling off-screen, and it breaks at the space *before* the URL, leaving the URL intact on the next line.

Leave `overflow-wrap` at its default `normal`: `anywhere`/`break-word` splits the URL mid-character, which reads as broken. The wrap is **copy-safe**: CSS line breaks insert no characters into the DOM, so `docsify-copy-code` (which reads `textContent`) still yields the verbatim one-line command. Prefer this over `white-space: pre` + horizontal scroll, which hides the tail of long commands.

(For *generated* `<pre><code>` blocks, also escape blank lines as `&#10;` entities; see [data-driven sites](data-driven-sites.md).)

### Inline code wraps like text

The core theme wraps inline code itself (`pre-wrap`, `overflow-wrap: break-word`), so a long token (a module source, a full URL) breaks inside a table cell or a callout rather than running past its edge. Mid-token is right here, unlike in a code block: the reader copies inline code by selecting it, and the break inserts no characters. docsify 4's theme kept inline code on one line, and its template carried a rule to undo that.

### Forcing a break at a chosen point

Word-boundary wrapping breaks *wherever the line fills up*, which for a long command often lands mid-URL (the browser treats the `-` in `ai-tools` or a `/` as a wrap point). To pin the break to a specific spot (after `add`, after `--global`), wrap the argument that should stay together in `<span class="nowrap">`: the line then breaks at the space before it and the run stays whole. The template ships the `.nowrap` helper plus a `:has(.nowrap)` hanging indent so the wrapped continuation reads as a continuation (`display: block; text-indent: -2ch`, with the left padding raised by the same `2ch` over the theme's `1.5rem`). The hanging indent is scoped to `:has(.nowrap)` on purpose: a global one would shift every line after the first in a normal multi-line code block. This needs a raw-HTML `<pre data-lang="sh">` block (not a fenced ` ``` ` block, since Prism would rebuild the DOM and drop the span), so it costs syntax highlighting for that block; reach for it only where the forced break matters. `data-lang` is required for `docsify-copy-code` to attach a button.

## Callouts

docsify renders GitHub's alerts (`> [!NOTE]` … `> [!CAUTION]`) as a
`.callout.<type>` box, and its own `?>` and `!>` as a tip and an important one.
The core theme marks the type with an icon drawn in CSS, which a screen reader
doesn't announce, so the `callouts` plugin titles each box in words, as GitHub
does (`<span class="callout-title">Note</span>`). One `--alert-color` per type
draws the left rule, the title, and the title's icon; the template turns the
theme's icon off (`--callout-charm-content: none`) and draws its own in the
title, masked like the copy button's.

docsify makes a box of any `> [!WORD]`, so a type outside GitHub's five gets one
too, with no title unless the site lists it in `calloutTitles`; the plugin reads
that on every page rather than once, so a shared loader can set it late. Until
the site gives such a type a color and an icon, its title falls back to the text
color and a plain ring, where an unset mask would paint a solid square.
flexible-alerts' options (`[!NOTE|label:…]`) don't parse at all. `update.py`
reports an untitled type and an option alike (`LINT-11`); the recipe is
[a type of the site's own](docsify.md#a-type-of-the-sites-own).

## Copy button: clipboard glyph → green check → revert

`docsify-copy-code` ships a hard-cornered label block pinned to the code panel's corner that slides a "Copied" word out on success, which is noisy. The template restyles it to a compact 30×30 clipboard-icon button that reveals on `pre:hover` (and keyboard `:focus`), flips to a green check on copy, then reverts. The plugin toggles `.success`/`.error` on the button; every visual keys off those states.

Mechanics worth preserving when editing:

- **Icon via `mask-image`, not `content`.** `--icon-clipboard` and `--icon-check` are inline-SVG data URIs applied as a mask on the button's `::after`. A mask keys off the SVG's alpha, so `background-color` recolors the glyph; that's how the same element goes grey at rest (`--copy-btn-fg`) and green on `.success` (`--copy-btn-success-fg`). The SVG's own `stroke` color is irrelevant under a mask.
- **Hide the label visually, not from the accessibility tree.** The resting "Copy to clipboard" label is the button's only accessible name, so it's clipped to 1px (`clip-path: inset(50%)`) rather than `display: none`; an earlier template hid every `span` and left screen readers a nameless button. The slide-out "Copied"/"Error" words do go (`display: none`), and the plugin's own visually hidden `[aria-live]` span (v3 and later) announces the result instead. Don't add a rule that matches every `span` in the button: it hides the live region too.
- **A visible focus ring.** The plugin sets `outline: 0`; the template puts back a 2px `:focus-visible` outline in `--copy-btn-fg`, so a keyboard reader can see which block's button they're on.
- **Scope under `.markdown-section`.** The plugin's own rules are single-class (`0,0,1,0`); the template's `.markdown-section .docsify-copy-code-button` (`0,0,2,0`) outranks them regardless of stylesheet insertion order, so the restyle wins without `!important`.
- **Five palette vars** (`--copy-btn-bg`, `-bg-hover`, `-fg`, `-success-bg`, `-success-fg`) carry both themes through `light-dark()`, like every other themed value.

### Language label is hidden on purpose

docsify's core theme renders the fenced block's language as a label via `pre[data-lang]::after`, which sits in the same top-right corner as the copy button. The template hides it (`.markdown-section pre[data-lang]::after { display: none }`) so the corner belongs to the button alone; the language adds little next to syntax highlighting that already conveys it. `data-lang` itself stays on the element (Prism and `docsify-copy-code` both rely on it); only its `::after` label is suppressed.

### Pad the code, not the block

docsify's core theme pins `.markdown-section pre[data-lang]` to `padding: 0 !important` (and its border-radius, font family, font size and line height the same way), and gives the inner `code` the block's real padding: `padding-block: 1.5rem !important; padding-inline: 1.5rem !important`. A site rule that pads the `pre`, say to make room for a label drawn by `pre::before`, has no effect, so the label lands on the first line of code. Put the space on the `pre > code` instead, with `!important`. Its selector already matches core's `:is(.markdown-section pre[data-lang]) > code` specificity, so the site's later rule wins.

## Readable headings and visible code blocks

Three theme defaults need correcting:

- **Heading scale.** The core theme sets `h6` *below* body size, and the block that follows an `h6` with it, so a deeply-nested heading and its text are hard to read: a catalog nesting tier > team > plugin lands real headings at `h5`/`h6`. The template holds `h5`, `h6`, and the block after an `h6` at body size (`1rem`), and sizes backticked names in headings to `0.9em` of their heading rather than the small global code size.
- **Code-block fill.** `--codeblock-bg` must differ from the page background or the block has no visible box. In dark mode that means **not** `--dracula-bg` (which is `--color-bg`); the template uses the darker `#21222c`. With the fills equal, a code block reads as plain text and the copy button appears to float above it.
- **Syntax token colors.** The core theme colors Prism tokens for a light fill, and its dark add-on swaps in Material-style colors (`#c2e78c`, `#89ddff`, `#ffcb6b`) for a dark one; neither follows the template's toggle. In light mode a YAML key lands near 1.2:1 on the `#eeeee8` code fill. The template maps each token class to a `--code-token-*` semantic variable with both palettes. The Alucard hues sit near 4.2:1 on that fill, short of AA, so the light values are `color-mix(in srgb, <alucard> 80%, black)`, which clears 5.9:1; Dracula's `comment` is mixed toward white for the same reason. Swapping in a Prism theme stylesheet such as `dracula-prism` does not help: it is dark-only too. Diff lines (`.token.inserted`, `.token.deleted`) map to green and red so a `diff` block reads as one; they show only on a site whose `--langs` includes `diff`.
- **A theme toggle redraws the diagrams.** Mermaid bakes the theme's colors into each SVG when it draws it, and `mermaid.run` skips any element already marked `data-processed`, so calling it again after a toggle changes nothing: the diagram keeps the old theme's fills under the new theme's label color until the reader navigates away. `renderMermaid()` keeps each diagram's source in `data-source` on first render and puts it back, clearing `data-processed`, before a re-render. Route changes and the toggle both go through it.
- **Mermaid labels and highlighted nodes.** Mermaid's dark theme colors every label `#ccc`, which is 4.4:1 on its own `#585858` edge-label fill. Its rules are scoped by the SVG's id, so the template's `.mermaid :is(.nodeLabel, .edgeLabel, .cluster-label)` rule needs `!important` to set labels to `--color-text`. A page that calls out a node with `style <node> fill:<hex>` sets a fill and no label color, so the label keeps the theme's: readable on a mid-tone fill such as `#f96` in light mode, 1.3:1 on it in dark. The diagram can't fix this itself, because mermaid's parser rejects any parenthesis in `style` and `classDef`, `var()` included. Pages mark the node with `class <node> highlight` instead, and the template colors it from `--diagram-highlight-fill` and `--diagram-highlight-stroke`. In the hand-drawn look a fill is hatching: rough.js draws it as a stroked path ahead of the outline path, so the rule sets `stroke` on `path:first-child` and `path:last-child`, and the fill is a tint because the label has to read against both the hatch lines and the background between them.

## Design constraints

Three rules govern all the template's CSS:

1. **WCAG 2.1 AA contrast**: 4.5:1 for body text, 3:1 for large text and UI/graphical components. The Alucard light palette is tuned for this; if you adjust palette colors, run a contrast check on every foreground/background pairing. Notable trap: Dracula `comment` (`#6272a4`) is borderline against both backgrounds, so verify any text that uses it. Validate swapped-in Pro Alucard values with a tool like the [WebAIM Contrast Checker](https://webaim.org/resources/contrastchecker/); the Pro palette is optimized for editor UIs, not prose on `#f8f8f2`. Then run `scripts/docsify/check-contrast.js` on a served site: a color passes on the page background and fails on the backgrounds stacked on it. Alucard's accents are 4.6:1 on `#f8f8f2` and 3.9:1 on `--alucard-current` (table rows, blockquotes), which is why `--link-color` mixes `--alucard-cyan` 80% toward black. Plugins and the theme bring their own colors too: docsify's callout colors are tints made for a white page, which the `--alert-*-color` rules replace. The script's text walk skips `<svg>`, so it measures mermaid labels separately, against their node's fill or hatch and the background between the hatch lines.

2. **`light-dark()` for all themed values**: every semantic variable provides both theme values in a single declaration. Architecture: (a) both palettes defined unconditionally in `:root`, (b) `[data-theme]` selectors set only `color-scheme`, (c) all semantic mappings use `light-dark(light-value, dark-value)`. This makes it structurally impossible to forget a mode. The only remaining `[data-theme="light"]`/`[data-theme="dark"]` selectors are for the toggle icon show/hide (opacity/transform), which are structural, not color.

3. **Semantic color names only**: colors live in three layers: raw palette tokens (`--dracula-cyan`, `--alucard-purple`) defined once in the `:root` palette block; semantic variables (`--link-color`, `--hover-color`, `--corner-accent`) that map palette tokens to purpose via `light-dark()`; and CSS rules that reference **only** semantic variables. No palette token or hardcoded hex/RGB/HSL in an element rule.

   - `--link-color: light-dark(var(--alucard-cyan), var(--dracula-cyan));`: correct (semantic variable aliasing palette tokens)
   - `color: var(--link-color)`: correct (rule uses semantic variable)
   - `color: var(--dracula-cyan)`: wrong (palette token in a rule; won't communicate intent or adapt to themes)
   - `color: #8be9fd`: wrong (hardcoded value outside the palette block)
