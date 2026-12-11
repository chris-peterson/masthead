# Interactive recipes for docsify

A handful of small JS patterns recur across docsify sites that do more than serve pages. None are in the base template: add one only when the site needs it, wired into the same `hook.doneEach` callback the template already uses for Mermaid re-runs.

### Pin the document title to the page H1

Docsify's default behavior swaps `document.title` to the deep-linked heading's text whenever a `?id=…` anchor activates, so clicking a sub-anchor like `#/families?id=al2023-standard` leaves the browser tab labeled "Standard," with no page or site context. After every route render, restore the title to `<page H1> · <site name>`:

```javascript
hook.doneEach(function() {
  var siteName = 'Your Site Name';
  var pageH1 = document.querySelector('.markdown-section > h1');
  document.title = pageH1
    ? pageH1.textContent.trim() + ' · ' + siteName
    : siteName;
});
```

### Auto-open `<details>` on deep-link

Native `<details>` elements don't open from a URL hash on their own: an anchor like `#/status?id=asset` will scroll to the collapsed `<details id="asset">` and leave its body hidden. A target *inside* a collapsed `<details>` (one row of a closed group) is worse: it isn't rendered at all, so docsify scrolls to a box with no position. Force-open the target and every `<details>` around it after each route render:

```javascript
hook.doneEach(function() {
  var idMatch = window.location.hash.match(/[?&]id=([^&]+)/);
  if (!idMatch) return;
  var target = document.getElementById(decodeURIComponent(idMatch[1]));
  for (var el = target; el; el = el.parentElement) {
    if (el.tagName === 'DETAILS') el.open = true;
  }
});
```

This pairs well with `<details>` for any collapsible group view (compliance report cards, FAQ pages, audit logs). Any other fold a site applies with `display: none`, such as a default "in use only" filter, needs the same treatment: reveal the target in `doneEach` when it's inside one. Opening an enclosing fold moves the target after docsify measured it, so the landing depends on the correction in *Async rendering above the target* below.

#### Auxiliary `<details>` above the target need build-time `open`

Docsify's `?id=` resolver snapshots `getBoundingClientRect().top` once at tween construction, before `doneEach`. Opening auxiliary `<details>` in JS after the snapshot leaves the scroll landing partway down the wrong row. Bake `open` into the HTML at build time for any rows expected to be expanded on first paint:

```html
<details class="report-row" id="asset" open>
```

Reserve JS auto-open for the target row only; expanding it after the tween is safe because its top doesn't move.

### Deep-linked anchors landing off-target: sticky headers and post-snapshot reflow

Docsify snapshots the target's `getBoundingClientRect().top` **once**, at tween construction (before `doneEach`), and animates to that fixed value over ~500ms; it never re-measures. So a `?id=` deep-link lands wrong whenever the target's real position differs from that single snapshot. Three causes, three fixes: a sticky header, layout you can settle before the snapshot, and async rendering you can't. (A `ResizeObserver` that re-scrolls on every reflow is fighting docsify, not cooperating with it; don't reach for it.)

**A sticky/fixed header overlaps the target → set `topMargin`.** If the site has a sticky element at the top of the content column (a CTA bar, a persistent notice), a *correctly*-scrolled heading lands at viewport top, i.e. *behind* the header. `topMargin` is docsify's own config field for exactly this: the offset it subtracts when scrolling to an anchor, so the heading lands below the header instead.

```javascript
window.$docsify = {
  auto2top: true,
  topMargin: 74,   // sticky header height (~58px) + breathing room
  // ...
};
```

It's global (one value for every page), so pages without the header get that much blank space above an anchored heading. That's usually fine as breathing room; there's no per-page `topMargin` short of a custom scroll shim. The standalone base template ships no sticky content header, so it leaves `topMargin` at its default `0`; add it per site when you introduce one. A family of sites behind a shared loader with a fixed titlebar is such a site: the loader must set `topMargin` or every deep-linked anchor (including a page's own H1 via `?id=`) lands behind the titlebar. See [the shared loader](docsify-shared-loader.md).

**Layout above the target changes after the snapshot → make it final before render.** Anything that shifts content *above* the target after the snapshot pushes the heading off by that delta, landing it off-screen. When the change is yours to schedule, settle the layout before the snapshot rather than re-scrolling after:

- **Auxiliary `<details>` opened in JS:** bake `open` into the HTML at build time (see *Auxiliary `<details>` above the target* above; same root cause).
- **Route-conditional CSS that changes page height,** such as a density/spacing class applied on only one route. Toggle it in `beforeEach` (which runs *before* render and the snapshot), on a stable ancestor like `<body>`, **not** in `doneEach` (which runs after). Drive the CSS off the `body` route class so the tightened layout is already in place when docsify measures:

  ```javascript
  hook.beforeEach(function (content) {
    document.body.classList.toggle('route-plugins', /^#\/plugins(\?|$)/.test(location.hash));
    return content;
  });
  ```
  ```css
  body.route-plugins .markdown-section h4 { margin-top: 24px; }   /* tighter list rhythm */
  ```

  Applying the same class in `doneEach` (on `.markdown-section`) is the trap: the spacing tightens *after* docsify has already scrolled, every heading shifts up, and the deep-linked anchor ends up above the viewport. The tell is a *constant* overshoot equal to the layout delta on every load of that page.

**Async rendering above the target → re-scroll once it settles.** Mermaid diagrams and images without fixed dimensions reach their real height after the snapshot, and nothing in the site can make them final first. Each one above the target pushes it down, so a deep link lands short by their combined height, and the further down the page, the more there is to push. On a long page with a few diagrams it lands more than a screen short. The base template's `deepLinkSettle` plugin handles it: after `doneEach`, it polls on `requestAnimationFrame` until every `.mermaid` above the target has an `<svg>`, every `<img>` above it is `complete`, docsify's 500ms tween has had time to finish, and `scrollY` has held for three frames, then scrolls once, honoring `topMargin`. Three conditions are required:

- **Wait out the whole tween; a still `scrollY` doesn't mean it's done.** docsify's tween eases out, so its tail holds `scrollY` still for several frames before its last write, and that write lands after the correction and undoes it. A tween aimed past the top or bottom of the page (a target measured while hidden) writes a value the browser clamps, so `scrollY` doesn't move for its whole run. Both pass a three-still-frames check alone. The tell is a landing that's off by a constant amount on one page and right on the next reload.

- **Only wait on content above the target, and make it load.** Content below can't move it, and a lazy-loaded image below the fold never completes until the reader scrolls to it. Footnote back-reference emoji are the usual case, and waiting on them stalls the correction until the frame cap expires. A lazy image *above* the target stalls it the same way once the page has scrolled past it (docsify renders `:+1:` and friends as `<img class="emoji" loading="lazy">`), so switch each incomplete one above the target to `loading = 'eager'` before waiting on it.
- **Scroll once, and only when off by more than a couple of pixels.** It is a bounded correction after docsify's own scroll, not a loop that re-scrolls on every reflow.

A shared loader runs the same correction for mermaid; see *Deep-link below a mermaid diagram lands short* in [the shared loader](docsify-shared-loader.md).

Verify with Playwright, not a screenshot: compare the heading's `getBoundingClientRect().top` to the sticky header's `.bottom` (a clean landing sits just below it), and toggle the route class to confirm the position delta equals the overshoot.

### Mermaid `click` links change the URL but don't scroll

A mermaid node with `click A "#/page?id=heading"` renders as an SVG `<a>`, and clicking it updates the hash without moving the page. docsify tells a link click from back/forward by checking whether the click's target, or its parent, has `tagName === 'A'`. An SVG `<a>` reports lowercase `'a'`, and the click lands on a `<p>` inside the node's label anyway, so docsify classes the hash change as history navigation and skips its `?id=` scroll. The base template's `mermaidLinks` plugin cancels the SVG link's click and replays it on a temporary HTML `<a>` with the same href, which docsify handles like any other link (scroll, sidebar highlight). A click with a modifier key, or on a link with a `target`, passes through, so opening a node in a new tab still works.

Verify by clicking a node with Playwright and reading `getElementById(id).getBoundingClientRect().top`; a target near the end of the page stops at the maximum scroll instead of reaching 0.

### A click handler that stops propagation turns its links into back/forward

docsify listens for link clicks on `window`. A delegated `document` click handler that calls `stopPropagation()` on a link (a row anchor that sets the hash itself, a copy-link icon) keeps the click from reaching that listener, so docsify classes the hash change as history navigation and doesn't scroll. On a same-page `?id=` link the page doesn't move at all. Call `preventDefault()` to keep the link from toggling a parent `<summary>`, and let the click propagate.

### Style the search match highlight

docsify 5's search wraps each match in a `<mark>`, colored by the theme's `--mark-bg` and `--mark-color`. The template sets the pair for both modes: Dracula yellow behind the page's dark text in light mode and its background color in dark, which clears AA in each. A site that recolors the highlight sets those two variables rather than styling `mark`, and checks the pair against WCAG AA in both themes (`check-contrast.js` searches for the first page's heading and measures the results).

The clear button needs nothing: docsify 5 draws it inside the input's right edge, in `--theme-color`. (docsify 4's sat as a block past the input, with an SVG its theme painted `!important`; a docsify 4 site's restyle of it is one of the local edits the move to 5 drops.)

Verify in a browser (Playwright), and remember docsify caches `index.html`: test a restyle on a fresh port or with a cache-busting query, or the old CSS silently masks the fix.

### Search indexes the raw markdown: hand it the rendered text instead

The search plugin builds its index from `marked.lexer` tokens and stores each block's `token.text`, which is the block's markdown source. Every result it draws inherits that:

1. **Snippets show markdown links, backticks, bold, and raw HTML.** The plugin cuts each snippet from that source and joins several fragments with `...`, so a link or a tag can also be cut partway through.
2. **A heading that is a link, or carries a tag, gets a raw title.** `##### [`beacon`](https://…)` indexes with the title ``[`beacon`](https://…)``. On docsify 4 it was worse: the plugin slugified that whole string, so the result linked to `?id=beaconhttpschris-petersongithubiobeacon` while the rendered heading's id was `beacon`, and the hit landed nowhere. docsify 5 slugs the page's heading and the index's from the same markdown source with link syntax and tags stripped, so the ids agree; the title is still raw. Catalog pages whose entries are linked headings are exactly this shape.

Fix it where the index is built, not in the results panel. The plugin reads `window.marked.lexer` when it indexes a page, so give it a lexer whose tokens carry the text the page renders: render each block, take its `textContent`, and let the plugin cut, escape, and highlight that. Once a heading's text is plain, the plugin slugs the plain text, which can differ from the id docsify gave the heading: docsify 5 trims a heading's source before it strips the tags, so `<img …> Name` keeps its space and gets the id `-name`, where `Name` slugs to `name`. When they differ, the lexer appends docsify's own `:id=` heading option carrying the page's id, which the plugin honors.

Pages are unaffected: docsify renders them through the `marked` it captured at startup, so swapping the `window.marked` object changes only what search sees.

The template ships this as its `search-plain-text` block, and `/masthead:update-docs` carries it into a site made before it; read the block there rather than copying it from here. It is written against docsify 5's `marked`, whose renderer methods take a token: a docsify 4 site's copy, written for `heading(text)`, indexes a heading nested in a quote as `[object Object]` once the site moves to 5.

Four traps, each found by running `scripts/docsify/check-search.js`:

- **Don't call `Docsify.slugify` to get a heading's page id.** It keeps a per-page count for duplicate headings, and the index's own `slugify` call on the same id then comes out `<id>-1`. `pageId` copies its rules without the count.

- **Render a heading inline, not as a block.** docsify's heading renderer runs `slugify`, which counts every heading it sees per page. Rendering the heading for the index advances that count, and the index's own slug then comes out `<id>-1` for every heading on the site.
- **Rendering `1. Install` as a block makes it a list item** and drops the number, which is the other reason headings go through `parseInline`.
- **Keep code blocks as their source**, which is what the reader sees, but drop mermaid blocks: their source is diagram syntax, not text anyone searches for.

Three more that `check-search.js` can't see, because it skips H1s, pages outside the sidebar, and the cache:

- **Append `:id=` only when the ids differ.** The plugin reads an option's value up to the first character outside `[\w%-]`, so an id carrying `↗` or an accented letter comes back cut short. Such a heading's plain text already slugs to the page's id, so it needs no option; the lexer logs the rare one that needs an option it can't carry.
- **Render nested headings without docsify's heading renderer.** A `> ## Note` inside a blockquote or list goes through it when its block renders, which advances the slug count and adds the heading to the page's table of contents.
- **Set `search.namespace`, and change it when what gets indexed changes.** The plugin caches its index in the browser (IndexedDB on docsify 5, localStorage on 4) for `maxAge` (a day by default), so a returning reader keeps the old index until it expires.
- **Start `search.namespace` with `location.pathname`.** The plugin keys the index by `docsify.search.index/<namespace>`, and browser storage is per origin. GitLab Pages serves a group's sites and each site's preview deployments from one origin (`<group>.pages.<host>/<project>/`), so a fixed name lets one site, or a preview, serve another's cached index.

What's left is docsify's own: it cuts the snippet from the HTML-escaped string, so a cut can land inside `&lt;` and leave `lt;` at a fragment's edge. That needs a change to the plugin, not to its input.

`search.depth` has to reach the linked headings for any of this to show up; a catalog of `#####` entries needs `depth: 5`. Verify with the check below rather than a hand-picked query or two: every search the agent tried by hand in the session that produced this recipe's first version was a query that happened to work.

### Check search the way a reader uses it

`scripts/docsify/check-search.js` is one async function that runs inside a served page. It visits every page the sidebar links, records the ids each renders, searches for every heading, and reports three kinds of problem:

| Kind | Means |
|---|---|
| `raw-markup` | a result title or snippet showing markdown link syntax, an HTML element, or a comment (backticks count in titles only); a `<word>` placeholder is page text, not markup |
| `dead-link` | a result whose `?id=` matches no id on the page it opens |
| `not-found` | a heading that returns no result titled with its own text (`search.depth` too shallow, or a raw-markdown title) |

Pass the file's contents as the function to Playwright MCP's `browser_evaluate` (or to `page.evaluate()`) on any page of the site. It is clean when `problems` is empty. Run it after any change to search config, to the plain-text indexing above, or to a page that authors raw HTML, and before the before/after screenshots for a review: it covers every heading, where a screenshot covers the one query someone thought to type.

### Build the page-contents rail from ids, not from heading HTML

The template ships a rail built this way (the `pageToc` plugin; see
[the template notes](docsify-template.md#page-contents-rail)). What follows is
why, and what to add when a site's rail needs more than headings.

`docsify-plugin-toc` copies each heading's `innerHTML` into its row. On a heading whose text is a link, the in-page anchor docsify renders is empty and the text is the outbound link, so the copied row links off-site. Anything a plugin appended to the heading (copy-link or source buttons) rides along too. When a site has such headings, build the rail itself from each heading's `id` and text:

- **Rows link to `#/<route>?id=<id>`**, labelled from a clone of the heading with the appended tools removed.
- **Indent by nesting, not by tag level.** A page that puts `h5` entries directly under an `h2` is one step in, not three: keep a stack of open levels, pop while the top is `>=` the current level, and the stack's length is the depth.
- **Sections that aren't headings can join the rail.** A data-driven tree (a catalog built from JSON) has group rows that are the page's real sections; give them ids, add them to the rail's selector, and rebuild the rail when the tree re-renders (a custom event from the render works). A click on one of those rows has to open collapsed ancestors and do its own scroll, since docsify only scrolls to headings.
- **One landing offset for every scroll.** With a fixed top bar and a sticky in-page bar, a deep link, a rail click, and the scroll-spy all need the same "below the chrome" figure; compute it in one function from the elements' live heights rather than restating numbers.
- **Highlight what's being read.** "Last section whose top passed the bar" lags when a section starts just below the bar; "next section within the top quarter" jumps ahead on a page of short entries. Use the first rule, and advance to the next section only when the current one has already scrolled out of sight.

### Click-to-copy: GitHub-style popout button, not the value itself

For rendered identifiers a reader is likely to paste elsewhere (full image names, build identifiers, pipeline URLs), surface a small copy affordance, but **not by making the value text itself clickable**. The value should remain a normal anchor (so click navigates to its in-page hash if it has one) and the copy goes to a sibling button:

```html
<span class="copy-group">
  <a class="heading-link" href="#/families/...?id=..."><code>acme-web-2024-06-x86_64</code></a>
  <button type="button" class="copy-button" data-copy="acme-web-2024-06-x86_64"
          aria-label="Copy acme-web-2024-06-x86_64" title="Copy">
    <i class="fa-regular fa-copy" aria-hidden="true"></i>
  </button>
</span>
```

The button is `opacity: 0` at rest, revealed on `:hover` / `:focus-within` of the group. Click swaps the icon to `fa-check` for ~1.2s, then reverts. **Call `button.blur()` after the success state ends**; otherwise `:focus-within` keeps the button visible and it looks stuck on.

Avoid: whole-value click-to-copy (fights the wrapping anchor's navigation), floating "copied" pills (clipped by `.markdown-section`'s `overflow-x: hidden`), in-place text swap (jarring, unfamiliar).

Wrapping anchors that contain a copy-target should drop their hover-underline so it doesn't compete with the popout button:

```css
.markdown-section .heading-link:has(.copy-group):hover { border-bottom-color: transparent; }
```

`:has()` is well-supported in modern browsers (Chrome 105+, Safari 15.4+, Firefox 121+).

### Shareable row anchors (hover-reveal chain-link icon)

Docsify auto-anchors headings, so a reader can deep-link to any section. It does *not* anchor table rows or list items, so there's no way to point someone at a specific pattern row, anti-pattern, or glossary entry. Add a GitLab/GitHub-style affordance: a faint chain-link icon that appears on row hover and, when clicked, navigates to that row's anchor and copies the share URL to the clipboard.

The author drops a manual empty `<a id="…"></a>` marker into the row or list item; a plugin decorates each marker with the icon. Empty-and-`id` is the signal: text-bearing anchors are normal links or docsify's own heading anchors and are left alone.

```html
| Pattern | When to use |
| --- | --- |
| <a id="feedback-backpressure"></a>Feedback Backpressure | … |
```

```javascript
// Registered in $docsify.plugins; under a shared loader, see its ordering caveat.
function rowAnchors(hook, vm) {
  hook.doneEach(function () {
    var section = document.querySelector('.markdown-section');
    if (!section) return;
    var path = (vm.route && vm.route.path) || '';
    section.querySelectorAll('a[id]').forEach(function (a) {
      // Decorate only manual, empty <a id></a> markers; headings get docsify's own handling.
      if (a.getAttribute('data-row-anchor') || a.textContent.trim()) return;
      a.setAttribute('data-row-anchor', '1');
      var hash = '#' + path + '?id=' + a.id;
      var link = document.createElement('a');
      link.className = 'row-anchor';
      link.href = hash;
      link.innerHTML = '<svg viewBox="0 0 24 24" width="0.85em" height="0.85em" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>';
      link.title = 'Link to this item (copies URL)';
      link.setAttribute('aria-label', 'Link to this item');
      link.addEventListener('click', function () {
        if (navigator.clipboard) {
          navigator.clipboard.writeText(location.href.split('#')[0] + hash).catch(function () {});
        }
      });
      a.parentNode.appendChild(link);
    });
  });
}
```

The icon stays invisible at rest and fades in on row hover (or keyboard focus), so it never clutters the table:

```css
.markdown-section .row-anchor {
  opacity: 0;
  margin-left: 0.4em;
  color: var(--link-color);
  text-decoration: none;
  vertical-align: middle;
  transition: opacity 0.15s ease;
}
.markdown-section .row-anchor svg { vertical-align: middle; display: inline-block; }
.markdown-section tr:hover .row-anchor,
.markdown-section li:hover > .row-anchor,
.markdown-section .row-anchor:focus { opacity: 0.55; }
.markdown-section .row-anchor:hover { opacity: 1; text-decoration: none; }
```

Same `?id=` deep-link the title-pinning and auto-open patterns above already handle. Pairing this with **Pin the document title to the page H1** keeps the tab labeled by page, not by the clicked row. Under a shared loader, this registers through `$docsify.plugins` and so is subject to the late-registration trap in *Registration order in the shared loader* ([the shared loader](docsify-shared-loader.md)): load it before docsify core.

### An interactive chart page: canvas colors, view state, a wide stage

A page that draws a live chart (a canvas of moving marks over an SVG layout, fed
from a JSON file the build writes beside the pages) runs into four traps the
prose pages never hit. Wire it from `doneEach` like the rest, as one
`setupX()` that finds its root and returns when it isn't on the page.

**Resolve colors through a computed `color`, never `getPropertyValue`.** Every
themed value in the template is a `light-dark()` pair, and reading a custom
property returns its declared text: `light-dark(#0b7c8c, #8be9fd)`, which a
canvas `fillStyle` silently rejects, so marks paint black or not at all. A
probe element resolves it in the current scheme:

```javascript
var probe = document.createElement('i');
probe.hidden = true; root.appendChild(probe);
function color(token) {
  probe.style.color = 'var(' + token + ')';
  return getComputedStyle(probe).color;     // "rgb(11, 124, 140)"
}
```

Cache the results, and clear the cache and redraw when the theme changes: a
`MutationObserver` on `<html>`'s `data-theme`, plus a `change` listener on
`matchMedia('(prefers-color-scheme: dark)')` for readers on the system setting.
SVG `fill`/`stroke` attributes take the same resolved value, or set them as
`style` properties with `var()` so the cascade does the work.

**Keep view state in the route's query, and sync it yourself.** Filters belong
in the URL so a link carries them (the template keeps `localStorage` for chrome
preferences). Write them with `history.replaceState` on the hash
(`#/flow?groups=a,b`), which neither adds a history entry nor makes docsify
re-render. The catch runs the other way: docsify doesn't re-render for a
query-only change either, so a pasted link to the same page fires no
`doneEach`. Listen for `hashchange`, check that the page is still the one on
screen, and re-read the query:

```javascript
window.addEventListener('hashchange', function () {
  if (chart && chart.root.isConnected && location.hash.indexOf('#/flow') === 0) chart.syncFromUrl();
});
```

**Clear the hover state on every redraw.** A click that filters usually lands
on the thing the pointer is over, so the hover that dimmed everything else is
still set when the chart redraws, and the filtered chart comes back dimmed.
Start each render by dropping the hover set and its class; dim only from
`pointerenter`.

**Give the chart its own width, and its own lifetime.** The content column caps
prose at a readable width; lift it for this page only with
`.markdown-section:has(.flow) { max-width: none; }`, and put the chart in a
stage with `overflow: auto` and a fixed height, so its column headers can be
`position: sticky` inside it. Load a heavy library (d3, a layout plugin) the
first time the page opens, by appending a `<script>` and awaiting its `load`,
so the rest of the hub never pays for it. A docsify route change replaces the
page's DOM but not your `requestAnimationFrame` loop or `window` listeners:
`setupX()` stops the previous instance whenever its root is gone or has been
replaced.

### Version persisted UI state

When a docsify site uses `localStorage` for client-side filter state, persisted values can outlive a schema/semantic change and leave returning visitors with a "broken default." If you flip the meaning of a stored value (e.g. inverting a toggle's pressed/unpressed semantics, or changing a single-select to multi-select), bump the storage key:

```javascript
// Bumped from `catalog-arch-excluded`; the older key was written
// under inverted semantics and would otherwise leave returning
// users with a stale filtered state.
var FILTER_KEY = 'catalog-arch-filter';
```

The old key is orphaned and ignored. localStorage is invisible to grep, so when in doubt, version it.
