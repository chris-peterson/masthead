#!/usr/bin/env python3
"""Bring the branch-preview guidance when a GitLab pipeline with a Pages job
comes into context.

    pages-guidance.py post-tool-use   PostToolUse on Read, Edit, Write, Bash
    pages-guidance.py after-compact   SessionStart, matcher compact

post-tool-use reads the hook's JSON on stdin. When the tool touched
`.gitlab-ci.yml` or a file it includes locally, and the pipeline has a Pages job
that doesn't already publish previews, it prints the "Branch previews" section
of skills/init-docs/references/ci-integration.md as context, and names any job
that can publish a branch over the live site. It does that once per session: a
marker under the plugin's data directory records that it has. after-compact
removes the marker, since a compaction can drop the text it injected.

Silent, and exit 0, in every other case, errors included: a hook that fails
should cost the session nothing.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
REFERENCE = PLUGIN / "skills" / "init-docs" / "references" / "ci-integration.md"
sys.path.insert(0, str(PLUGIN / "skills" / "init-docs" / "scripts"))
import pages_jobs  # noqa: E402


def state_dir():
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(tempfile.gettempdir(), "masthead")
    return Path(base) / "pages-guidance"


def marker(session):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session or "no-session")
    return state_dir() / safe


def toplevel(start):
    r = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(r.stdout.strip()) if r.returncode == 0 else None


def touched(event):
    """The repo whose pipeline the tool touched, or None."""
    tool, args = event.get("tool_name"), event.get("tool_input") or {}
    cwd = Path(event.get("cwd") or os.getcwd())
    if tool in ("Read", "Edit", "Write", "MultiEdit"):
        path = args.get("file_path")
        if not path:
            return None
        path = (cwd / path).resolve()
        repo = toplevel(path.parent if path.parent.is_dir() else cwd)
        if repo and path in {p.resolve() for p in pages_jobs.ci_files(repo)}:
            return repo
        return None
    if tool == "Bash":
        command = args.get("command") or ""
        if not command:
            return None
        repo = toplevel(cwd)
        if not repo:
            return None
        files = pages_jobs.ci_files(repo)
        try:
            words = shlex.split(command)
        except ValueError:
            words = command.split()
        names = {p.name for p in files} | {p.relative_to(repo).as_posix() for p in files}
        if any(Path(w).name in names or w in names for w in words):
            return repo
    return None


def section(text, heading):
    m = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else ""


def message(repo, jobs, branch):
    lines = ["masthead: this GitLab pipeline publishes a Pages site."]
    for j in jobs:
        where = f"`{j['file']}:{j['line']}`, job `{j['name']}`"
        if j["status"] == "off-default":
            lines.append(f"- {where} can run on a branch other than {branch} and sets no `pages.path_prefix`: "
                         "a run there (by hand, or from a branch pipeline) publishes that branch over the live "
                         f"site. Limit it to {branch}, or publish other branches as previews, which needs GitLab "
                         "Premium or Ultimate, so ask the user which tier the project is on first.")
        else:
            lines.append(f"- {where} publishes from {branch} only. Keep it that way when editing it; to see a "
                         "branch's site, add previews as below rather than running the job on the branch.")
    guidance = section(REFERENCE.read_text(encoding="utf-8"), "Branch previews")
    if guidance:
        lines += ["", "From masthead's CI reference (skills/init-docs/references/ci-integration.md):", "",
                  "## Branch previews", "", guidance]
    return "\n".join(lines)


def post_tool_use():
    event = json.load(sys.stdin)
    mark = marker(event.get("session_id"))
    if mark.exists():
        return
    repo = touched(event)
    if not repo:
        return
    branch = pages_jobs.default_branch(repo)
    jobs = [j for j in pages_jobs.pages_jobs(repo, branch) if j["status"] != "previews"]
    if not jobs:
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": message(repo, jobs, branch),
    }}))
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.touch()


def after_compact():
    event = json.load(sys.stdin)
    marker(event.get("session_id")).unlink(missing_ok=True)


def main():
    try:
        {"post-tool-use": post_tool_use, "after-compact": after_compact}[sys.argv[1]]()
    except Exception:  # noqa: BLE001  a hook's failure is the session's noise
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
