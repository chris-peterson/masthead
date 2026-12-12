#!/usr/bin/env python3
"""Find a GitLab pipeline's Pages jobs and say where each can publish from.

A Pages job that can run on a branch other than the default one, and sets no
`pages.path_prefix`, publishes that branch's site over the live one: run it by
hand on a feature branch and every reader sees the branch. This module is the
one detector for that, shared by update.py's LINT-13 finding and the hook that
brings the branch-preview guidance when a pipeline comes into context, so the
two can't disagree on what counts.

A Pages job is a job with the `pages:` keyword (any value but `false`), or the
legacy job named `pages`. Each one found gets a status:

  previews       it sets pages.path_prefix, so a branch lands beside the site
  default-only   every rule that can run it is limited to the default branch
                 (or to tags), so only the default branch publishes
  off-default    some rule, or the lack of any, lets another branch run it

The pipeline is read from `.gitlab-ci.yml` and the files it includes locally
(`include: local:` or a bare path, globs too), not through a YAML library, so
the hook needs nothing beyond the standard library. It reads the shapes GitLab's
docs and masthead's own job use; `extends:` of a job in the same pipeline is
followed one level. What it can't read (`!reference`, a rule with no `if:`)
counts as able to run anywhere, the side that warns.

    pages_jobs.py [REPO_PATH] [--json]
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

CI_FILE = ".gitlab-ci.yml"
COMMIT_REFS = ("$CI_COMMIT_BRANCH", "$CI_COMMIT_REF_NAME")


def default_branch(repo):
    def git(*args):
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""
    ref = git("symbolic-ref", "refs/remotes/origin/HEAD")
    if ref:
        return ref.rsplit("/", 1)[-1]
    return git("branch", "--show-current") or "main"


# ── Reading the YAML we need ────────────────────────────────

def _strip_comment(line):
    """Drop a trailing comment: a # at the start or after whitespace, outside quotes."""
    quote = None
    for i, c in enumerate(line):
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1].isspace()):
            return line[:i].rstrip()
    return line.rstrip()


def _lines(text):
    """(lineno, indent, content) for each line with content."""
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw.replace("\t", "  "))
        if line.strip():
            out.append((n, len(line) - len(line.lstrip()), line.strip()))
    return out


def _unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1]
    return s


def _key(content):
    """('key', 'inline value') when the content is a mapping entry, else None."""
    m = re.match(r"^(\"[^\"]*\"|'[^']*'|[^\s:'\"][^:]*?)\s*:(?:\s+(.*))?$", content)
    if not m:
        return None
    return _unquote(m.group(1)), (m.group(2) or "").strip()


def _block(lines, i):
    """The lines nested under lines[i]: everything after it indented deeper."""
    indent = lines[i][1]
    j = i + 1
    while j < len(lines) and lines[j][1] > indent:
        j += 1
    return lines[i + 1:j]


def _keys(block):
    """The mapping entries at the block's own (shallowest) level:
    {key: (lineno, inline value, nested lines)}."""
    if not block:
        return {}
    level = min(ind for _, ind, _ in block)
    out = {}
    for i, (n, ind, content) in enumerate(block):
        if ind != level:
            continue
        kv = _key(content)
        if kv:
            out[kv[0]] = (n, kv[1], _block(block, i))
    return out


def _items(inline, block):
    """A sequence's items, each as its text lines, from a flow list (`[a, b]`),
    a lone scalar, or a block of `- ` entries."""
    if inline:
        if inline.startswith("["):
            return [[_unquote(x)] for x in inline.strip("[]").split(",") if x.strip()]
        return [[_unquote(inline)]]
    if not block:
        return []
    level = min(ind for _, ind, _ in block)
    items = []
    for _, ind, content in block:
        if ind == level and content.startswith("-"):
            items.append([content[1:].strip()])
        elif items:
            items[-1].append(content)
    return items


def _item_fields(item):
    """A sequence item's mapping entries, flattened: {key: value}. A bare
    scalar item comes back as {'': value}."""
    fields = {}
    for text in item:
        if text.startswith("{") and text.endswith("}"):
            for part in text.strip("{}").split(","):
                kv = _key(part.strip())
                if kv:
                    fields[kv[0]] = _unquote(kv[1])
            continue
        kv = _key(text)
        if kv:
            fields[kv[0]] = _unquote(kv[1])
        elif not fields:
            fields[""] = _unquote(text)
    return fields


def parse(text):
    """The file's top-level entries: {name: (lineno, inline value, nested lines)}."""
    lines = _lines(text)
    out = {}
    for i, (n, ind, content) in enumerate(lines):
        if ind == 0:
            kv = _key(content)
            if kv:
                out[kv[0]] = (n, kv[1], _block(lines, i))
    return out


# ── The pipeline's files ────────────────────────────────────

def ci_files(repo):
    """`.gitlab-ci.yml` and every file it includes locally, in include order.
    Empty when the repo has no `.gitlab-ci.yml`."""
    repo = Path(repo)
    root = repo / CI_FILE
    if not root.is_file():
        return []
    seen, order, todo = set(), [], [root]
    while todo:
        path = todo.pop(0)
        if path in seen:
            continue
        seen.add(path)
        order.append(path)
        entries = parse(path.read_text(encoding="utf-8", errors="ignore"))
        if "include" not in entries:
            continue
        _, inline, block = entries["include"]
        if inline.startswith("{"):
            items = [[inline]]
        elif inline or any(c.startswith("-") for _, _, c in block):
            items = _items(inline, block)
        else:  # include: then a mapping (local: path)
            items = [[c for _, _, c in block]]
        for item in items:
            fields = _item_fields(item)
            local = fields.get("local") or fields.get("")
            if not local or "://" in local or set(fields) & {"project", "remote", "template", "component"}:
                continue
            pattern = local.lstrip("/")
            matches = sorted(repo.glob(pattern)) if any(c in pattern for c in "*?[") else [repo / pattern]
            todo.extend(p for p in matches if p.is_file() and p not in seen)
    return order


# ── Pages jobs ──────────────────────────────────────────────

RESERVED = {"default", "include", "stages", "variables", "workflow", "image", "services",
            "before_script", "after_script", "cache", "spec"}


def _default_only_if(expr, branch):
    """Whether a rule's `if:` limits it to the default branch, or to tags."""
    if "||" in expr:
        return False
    # A tag pipeline isn't a branch: `$CI_COMMIT_TAG`, or `$CI_COMMIT_TAG != null`.
    tag = re.search(r"(!?)\$CI_COMMIT_TAG\b(?:\s*(==|!=)\s*(\S+))?", expr)
    if tag and not tag.group(1):
        op, value = tag.group(2), _unquote(tag.group(3) or "")
        if op is None or (op == "!=" and value in ("", "null")):
            return True
    names = {"$CI_DEFAULT_BRANCH", branch}
    for a, b in re.findall(r"(\$\w+|\"[^\"]*\"|'[^']*'|[^\s=!&|()]+)\s*==\s*(\$\w+|\"[^\"]*\"|'[^']*'|[^\s=!&|()]+)", expr):
        a, b = _unquote(a), _unquote(b)
        if (a in COMMIT_REFS and b in names) or (b in COMMIT_REFS and a in names):
            return True
    return False


def _rules_default_only(inline, block, branch):
    """Whether every rule that can run is limited to the default branch."""
    items = _items(inline, block)
    if not items:
        return False
    for item in items:
        if any(t.startswith("!reference") for t in item):
            return False
        fields = _item_fields(item)
        if fields.get("when") == "never":
            continue
        if not _default_only_if(fields.get("if", ""), branch):
            return False
    return True


def _only_default_only(inline, block, branch):
    """`only:` as a list of refs, or with a `refs:` key."""
    keys = _keys(block) if not inline and block and not block[0][2].startswith("-") else {}
    if "refs" in keys:
        _, inline, block = keys["refs"]
    elif keys:
        return False
    refs = {_item_fields(i).get("", "") for i in _items(inline, block)}
    return bool(refs) and refs <= {branch, "tags", f"/^{branch}$/"}


def _job_keys(entry):
    return _keys(entry[2])


def pages_jobs(repo, branch=None):
    """Each Pages job in the pipeline: {file, line, name, status}, file relative
    to the repo. Empty when there's no `.gitlab-ci.yml` or no Pages job in it."""
    repo = Path(repo)
    branch = branch or default_branch(repo)
    jobs, workflow = {}, None
    for path in ci_files(repo):
        rel = path.relative_to(repo).as_posix()
        for name, entry in parse(path.read_text(encoding="utf-8", errors="ignore")).items():
            if name == "workflow":
                workflow = _keys(entry[2]).get("rules")
            elif name not in RESERVED:
                jobs[name] = (rel, entry[0], _job_keys(entry))

    def resolved(name, depth=0):
        rel, line, keys = jobs[name]
        keys = dict(keys)
        if depth < 3 and "extends" in keys:
            _, inline, block = keys["extends"]
            for item in _items(inline, block):
                parent = _item_fields(item).get("", "")
                if parent in jobs and parent != name:
                    for k, v in resolved(parent, depth + 1).items():
                        keys.setdefault(k, v)
        return keys

    pipeline_default_only = bool(workflow) and _rules_default_only(workflow[1], workflow[2], branch)
    out = []
    for name, (rel, line, _) in jobs.items():
        if name.startswith("."):
            continue
        keys = resolved(name)
        if "pages" in keys:
            _, inline, block = keys["pages"]
            if inline == "false":
                continue
            prefix = "path_prefix" in inline or "path_prefix" in _keys(block)
        elif name == "pages":
            prefix = False
        else:
            continue
        if prefix:
            status = "previews"
        elif "rules" in keys:
            status = "default-only" if _rules_default_only(keys["rules"][1], keys["rules"][2], branch) else "off-default"
        elif "only" in keys:
            status = "default-only" if _only_default_only(keys["only"][1], keys["only"][2], branch) else "off-default"
        else:
            status = "default-only" if pipeline_default_only else "off-default"
        out.append({"file": rel, "line": line, "name": name, "status": status})
    return out


def main():
    ap = argparse.ArgumentParser(description="List a GitLab pipeline's Pages jobs and where each can publish from.")
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    found = pages_jobs(args.repo)
    if args.json:
        print(json.dumps(found, indent=2))
        return
    for j in found:
        print(f"{j['file']}:{j['line']}  {j['name']}  {j['status']}")


if __name__ == "__main__":
    sys.exit(main())
