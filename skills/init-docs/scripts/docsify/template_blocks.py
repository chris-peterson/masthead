#!/usr/bin/env python3
"""The docsify template as named blocks, and the original a site was made from.

A marker comment (`<!-- masthead:block NAME -->`, `/* masthead:block NAME */`,
or `// masthead:block NAME`) starts a block, which runs to the next marker. The
lines before the first marker are the block named "document". Markers survive
into every generated site, so a site splits into the same blocks as the
template it came from.

A generated site is stamped with the version of masthead that wrote it and a
fingerprint of its template:

    <meta name="generator" content="masthead <semver>; template <fingerprint>">

update.py renders the stamped template with the site's own values to tell an
upstream change (the template moved on, the site's copy is untouched) from a
local edit (someone changed the site). An installed plugin is a plain copy, not
a git checkout, so fetch_original reads that template from the release tag the
stamp names, and keeps it only when its fingerprint matches the stamp's.

    python3 template_blocks.py fingerprint
"""

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "assets" / "docsify"
TEMPLATE = ASSETS / "index.html"
PLUGIN_ROOT = Path(__file__).resolve().parents[4]

FIRST_BLOCK = "document"
MARKER_RE = re.compile(r"masthead:block ([a-z0-9-]+)")
# The stamp line, filled or still a placeholder. It changes on every release,
# so blocks are compared without it.
GENERATOR_LINE_RE = re.compile(r'^\s*<meta name="generator" content="(?:masthead[^"]*|\{\{GENERATOR\}\})">\s*$')
STAMP_RE = re.compile(r'<meta name="generator" content="masthead (\S+); template ([0-9a-f]{12})">')

# Where released templates are read from: the tree at each release tag, as
# <source>/v<semver>/<path>. MASTHEAD_TEMPLATE_SOURCE points it elsewhere (a
# mirror, or a file:// tree in the tests).
SOURCE = "https://raw.githubusercontent.com/chris-peterson/masthead"
# The template's path in each release, newest first: init-docs since v0.4.0,
# bootstrap before the rename.
RELEASED_PATHS = (
    "skills/init-docs/assets/docsify/index.html",
    "skills/bootstrap/assets/docsify/index.html",
)
FETCH_TIMEOUT = 10


def normalize(text):
    """The text blocks are compared on: LF line endings, no trailing spaces, no
    stamp line, no trailing blank lines."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines = [l.rstrip() for l in lines if not GENERATOR_LINE_RE.match(l)]
    return "\n".join(lines).rstrip("\n") + "\n"


def split_blocks(text):
    """Split template or site text into an ordered list of (name, text). A name
    repeated in the same text gets a #2, #3 suffix so each block stays distinct."""
    blocks, name, buf, seen = [], FIRST_BLOCK, [], {}
    for line in normalize(text).rstrip("\n").split("\n"):
        m = MARKER_RE.search(line)
        if m:
            if buf or name != FIRST_BLOCK:
                blocks.append((name, "\n".join(buf) + "\n"))
            name, buf = m.group(1), []
            seen[name] = seen.get(name, 0) + 1
            if seen[name] > 1:
                name = f"{name}#{seen[name]}"
        buf.append(line)
    blocks.append((name, "\n".join(buf) + "\n"))
    return blocks


def has_markers(text):
    return bool(MARKER_RE.search(text))


def _hash(text, n):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


def fingerprint(template_text):
    return _hash(normalize(template_text), 12)


def plugin_version():
    """The version of masthead this checkout or install is."""
    pj = PLUGIN_ROOT / ".claude-plugin" / "plugin.json"
    try:
        return json.loads(pj.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        pass
    py = PLUGIN_ROOT / "plugin.yml"
    if py.is_file():
        m = re.search(r"^version:\s*(\S+)", py.read_text(encoding="utf-8"), re.MULTILINE)
        if m:
            return m.group(1)
    return "unknown"


def generator(template_text):
    """The stamp's content for a site rendered from template_text."""
    return f"masthead {plugin_version()}; template {fingerprint(template_text)}"


def read_stamp(site_text):
    """(masthead version, template fingerprint) from a site, or None."""
    m = STAMP_RE.search(site_text)
    return (m.group(1), m.group(2)) if m else None


def _get(url):
    """The text at url, or None when there's nothing there. Raises OSError when
    the source can't be reached."""
    try:
        with urllib.request.urlopen(url, timeout=FETCH_TIMEOUT) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    except urllib.error.URLError as e:
        if isinstance(e.reason, FileNotFoundError):  # a file:// source
            return None
        raise


def fetch_original(version, fp, get=_get):
    """The template a site stamped `masthead <version>; template <fp>` was made
    from, read from the v<version> tag. Returns (text, None), or (None, (cause,
    note)) when it can't be had, cause being one of:

      no-network   the source couldn't be reached
      no-tag       the tag has no template (an unreleased version?)
      mismatch     the tag's template isn't the one the stamp fingerprints
                   (a site made from an unreleased checkout?)
    """
    source = os.environ.get("MASTHEAD_TEMPLATE_SOURCE", SOURCE).rstrip("/")
    tag = f"v{version}"
    for path in RELEASED_PATHS:
        try:
            text = get(f"{source}/{tag}/{path}")
        except (OSError, ValueError) as e:
            return None, ("no-network", f"couldn't fetch the {tag} template from {source} ({e})")
        if text is None:
            continue
        got = fingerprint(text)
        if got != fp:
            return None, ("mismatch", f"the {tag} template is {got}, not the stamp's {fp} "
                                      "(a site made from an unreleased checkout?)")
        return text, None
    return None, ("no-tag", f"{source} has no template at {tag} (an unreleased version?)")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    text = TEMPLATE.read_text(encoding="utf-8")
    fp = fingerprint(text)
    if cmd == "fingerprint":
        print(fp)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
