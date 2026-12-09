#!/usr/bin/env python3
"""Screenshot every page of a docsify site in both themes, so a change to the
site (a template update, a move to a newer docsify) can be checked page by page
against how it looked before.

Serves DOCS_DIR on a local port, opens the home page and every page the sidebar
links, and saves a full-page shot of each in light and dark at a wide window,
plus the home page at phone width. Each shot's console errors, failed requests,
and whether docsify rendered its not-found page go in manifest.json beside the
images. Given --before (an earlier run's --out), it also writes compare.html,
each shot beside the earlier one, with what changed in their notes.

Run it once before the change and once after:

  uv run -q --with playwright==1.65.2 playwright install chromium
  uv run -q --with playwright==1.65.2 python3 screenshots.py docs --out <dir>/before
  # ... make the change ...
  uv run -q --with playwright==1.65.2 python3 screenshots.py docs --out <dir>/after --before <dir>/before

It needs the network: the site loads docsify and its plugins from a CDN.

Exit status: 0; 1 with --before when a shot has a problem (docsify's not-found
page, a script error, a failed request) its earlier shot didn't; 2 when it
can't run.
"""

import argparse
import functools
import html
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from update import parse_sidebar  # noqa: E402

THEMES = ("light", "dark")
WIDE, PHONE = 1280, 390
EXTERNAL_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.I)
NOT_FOUND_RE = re.compile(r"^\s*404\s*-\s*Not found", re.I)


def route_of(href):
    """The hash route a sidebar href opens, or None when it leaves the site."""
    if not href:
        return None
    href = href.strip().split(" ", 1)[0].strip("<>")
    if EXTERNAL_RE.match(href) or href.startswith("#"):
        return None
    path = unquote(href.split("?", 1)[0].split("#", 1)[0]).lstrip("./").lstrip("/")
    path = re.sub(r"\.md$", "", path, flags=re.I)
    if path.lower() in ("", "readme", "index"):
        return "/"
    if path.lower().endswith("/readme"):
        path = path[: -len("readme")]
    return "/" + path


def routes(docs):
    """The home route, then every route the sidebar links, each once, in sidebar order."""
    seen = ["/"]
    sidebar = docs / "_sidebar.md"
    if sidebar.is_file():
        for item in parse_sidebar(sidebar.read_text(encoding="utf-8", errors="ignore")):
            r = route_of(item["href"])
            if r and r not in seen:
                seen.append(r)
    return seen


def shot_name(route, theme, width):
    slug = re.sub(r"[^a-z0-9]+", "-", route.lower()).strip("-") or "home"
    return f"{slug}--{theme}" + ("" if width == WIDE else f"--{width}px")


def shots(docs):
    """(name, route, theme, width) for every shot a run takes."""
    out = [(shot_name(r, t, WIDE), r, t, WIDE) for r in routes(docs) for t in THEMES]
    out += [(shot_name("/", t, PHONE), "/", t, PHONE) for t in THEMES]
    return out


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def capture(docs, out):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("screenshots.py needs playwright; run it with "
                 "`uv run -q --with playwright==1.65.2 python3 screenshots.py ...`")
    out.mkdir(parents=True, exist_ok=True)
    handler = functools.partial(QuietHandler, directory=str(docs))
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # A query on the page URL keeps a browser from serving an index.html it cached.
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    base = f"{origin}/?v={int(time.time())}"
    local = lambda url: url.replace(origin, "", 1)  # the same path in every run, whatever the port
    manifest = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for name, route, theme, width in shots(docs):
                # A fresh context per shot: the theme is read once, on load, from
                # the saved choice (masthead's template) or the system's (most others).
                context = browser.new_context(color_scheme=theme, viewport={"width": width, "height": 900})
                context.add_init_script(
                    "try { localStorage.setItem('docsify-theme:' + "
                    f"location.pathname.replace(/\\/+$/, ''), {json.dumps(theme)}) }} catch (e) {{}}")
                page = context.new_page()
                errors, failed = [], []
                # A failed load is in failed_requests already, with its URL.
                page.on("console", lambda m, e=errors: m.type == "error"
                        and not m.text.startswith("Failed to load resource") and e.append(m.text.splitlines()[0]))
                page.on("pageerror", lambda x, e=errors: e.append(str(x).splitlines()[0]))
                page.on("response", lambda r, f=failed: r.status >= 400 and f.append(f"{local(r.url)} ({r.status})"))
                entry = {"name": name, "route": route, "theme": theme, "width": width}
                try:
                    page.goto(f"{base}#{route}")
                    page.wait_for_selector(".markdown-section", timeout=15000)
                    page.wait_for_load_state("networkidle")
                    page.wait_for_timeout(600)  # diagrams and the page-contents rail settle
                    text = page.inner_text(".markdown-section")
                    entry["title"] = page.title()
                    entry["not_found"] = bool(NOT_FOUND_RE.match(text))
                    page.screenshot(path=str(out / f"{name}.png"), full_page=True)
                except Exception as exc:  # a page that never rendered is a finding, not a crash
                    errors.append(f"never rendered: {exc}".splitlines()[0])
                    entry["not_found"] = False
                entry["errors"], entry["failed_requests"] = sorted(set(errors)), sorted(set(failed))
                manifest.append(entry)
                context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def notes(entry):
    if entry is None:
        return ["no shot"]
    out = []
    if entry.get("not_found"):
        out.append("docsify's not-found page")
    out += [f"error: {e}" for e in entry.get("errors", [])]
    out += [f"failed: {f}" for f in entry.get("failed_requests", [])]
    return out


def regressions(before, after):
    """{shot name: problems it has that its earlier shot didn't}, for shots with any."""
    b = {e["name"]: e for e in before}
    out = {}
    for e in after:
        earlier = set(notes(b[e["name"]])) if e["name"] in b else set()
        new = [n for n in notes(e) if n not in earlier]
        if new:
            out[e["name"]] = new
    return out


def summarize(heading, problems):
    """Print each distinct problem once, with the shots that have it."""
    shots_with = {}
    for name, ns in problems.items():
        for n in ns:
            shots_with.setdefault(n, []).append(name)
    if not shots_with:
        return
    print(f"{heading}:")
    for n, names in shots_with.items():
        where = names[0] if len(names) == 1 else f"{len(names)} shots ({names[0]}, ...)"
        print(f"  {n}  [{where}]")


def compare_page(before_dir, after_dir, before, after):
    """compare.html: every shot beside the earlier one, the after run's first."""
    b = {e["name"]: e for e in before}
    a = {e["name"]: e for e in after}
    names = [e["name"] for e in after] + [n for n in b if n not in a]
    new = regressions(before, after)
    rel = Path(os.path.relpath(before_dir, after_dir))
    rows = []
    for n in names:
        cells = []
        for label, entry, src in (("before", b.get(n), rel / f"{n}.png"), ("after", a.get(n), f"{n}.png")):
            img = f'<a href="{html.escape(str(src))}"><img src="{html.escape(str(src))}" loading="lazy" alt="{label}"></a>' if entry else ""
            ns = "".join(f"<li>{html.escape(x)}</li>" for x in notes(entry))
            cells.append(f"<td><div class=label>{label}</div>{img}<ul>{ns}</ul></td>")
        entry = a.get(n) or b.get(n)
        head = f'{html.escape(entry["route"])} &middot; {entry["theme"]} &middot; {entry["width"]}px'
        flag = " flag" if n in new else ""
        rows.append(f'<tr class="name{flag}"><th colspan=2 id="{n}">{head}</th></tr><tr>{"".join(cells)}</tr>')
    return f"""<!doctype html>
<meta charset="utf-8">
<title>Before and after</title>
<style>
  body {{ font: 14px system-ui, sans-serif; margin: 16px; background: #fff; color: #222; }}
  table {{ border-collapse: collapse; width: 100%; table-layout: fixed; }}
  th {{ text-align: left; padding: 16px 4px 4px; font-size: 15px; }}
  tr.flag th {{ color: #b00020; }}
  td {{ vertical-align: top; padding: 4px; }}
  img {{ width: 100%; border: 1px solid #ccc; }}
  .label {{ font-weight: 600; color: #555; }}
  ul {{ margin: 4px 0; padding-left: 18px; color: #b00020; }}
</style>
<h1>Before and after</h1>
<p>Each page in each theme, as it was beside as it is. A red heading has a
problem after the change that it didn't have before: docsify's not-found page, a
script error, or a failed request.</p>
<table>{"".join(rows)}</table>
"""


def main():
    ap = argparse.ArgumentParser(description="Screenshot every page of a docsify site in both themes.")
    ap.add_argument("docs", nargs="?", default="docs", help="the site's directory (default: docs)")
    ap.add_argument("--out", required=True, help="where to write the shots and manifest.json")
    ap.add_argument("--before", help="an earlier run's --out: also write compare.html pairing each shot with it")
    args = ap.parse_args()
    docs, out = Path(args.docs).resolve(), Path(args.out).resolve()
    if not (docs / "index.html").is_file():
        print(f"No docsify site at {docs}: there's no index.html.", file=sys.stderr)
        return 2
    manifest = capture(docs, out)
    print(f"{len(manifest)} shots in {out}")
    summarize("Problems", {e["name"]: notes(e) for e in manifest})
    if not args.before:
        return 0
    before_dir = Path(args.before).resolve()
    before = json.loads((before_dir / "manifest.json").read_text(encoding="utf-8"))
    (out / "compare.html").write_text(compare_page(before_dir, out, before, manifest), encoding="utf-8")
    new = regressions(before, manifest)
    summarize("New since before", new)
    print(f"Before and after: {out / 'compare.html'}")
    return 1 if new else 0

if __name__ == "__main__":
    sys.exit(main())
