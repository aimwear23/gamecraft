#!/usr/bin/env python3
"""Check every SKILL.md in this repo against the house standard (see AUTHORING.md).

Usage:
  python3 scripts/validate.py              # check all skills, exit 1 on any error
  python3 scripts/validate.py --scripts    # also run each shipped script with --help
  python3 scripts/validate.py --json       # machine-readable report
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import GROUP_KEYS, NAME_RE, ROOT, load_skills  # noqa: E402

REQUIRED_SECTIONS = ["## Check first", "## Playbook", "## Pitfalls", "## Done when"]
ROUTER = "gamecraft"
MIN_LINES, MAX_LINES = 80, 450
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
BANNED = [
    (re.compile(r"\binspired by\b", re.I), "credit line ('inspired by')"),
    (re.compile(r"^#+\s*(credits|acknowledg(e)?ments)\b", re.I | re.M), "credits/acknowledgements heading"),
]


def strip_code(text: str) -> str:
    """Remove fenced code blocks so links and headings inside code are ignored."""
    return re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)


def check_skill(s) -> list[str]:
    errs = list(s.errors)
    folder = s.path.name
    if s.group not in GROUP_KEYS:
        errs.append(f"unknown group folder '{s.group}'")
    if not s.name:
        errs.append("frontmatter has no name")
    elif not NAME_RE.match(s.name) or len(s.name) > 64:
        errs.append(f"name '{s.name}' must be lowercase-hyphenated and at most 64 chars")
    elif s.name != folder:
        errs.append(f"name '{s.name}' does not match folder '{folder}'")
    d = s.description
    if not d:
        errs.append("frontmatter has no description")
    else:
        if not 40 <= len(d) <= 1024:
            errs.append(f"description is {len(d)} chars (needs 40-1024)")
        if "use when" not in d.lower():
            errs.append("description lacks a 'Use when' trigger")
    if "__bad__" in s.frontmatter:
        errs.append("frontmatter has lines that are not 'key: value' (description must be one line)")
    if not MIN_LINES <= s.lines <= MAX_LINES:
        errs.append(f"SKILL.md has {s.lines} lines (needs {MIN_LINES}-{MAX_LINES})")
    prose = strip_code(s.body)
    if s.name != ROUTER:
        pos = -1
        for sec in REQUIRED_SECTIONS:
            m = re.search(r"^" + re.escape(sec) + r"\b", prose, re.M)
            if not m:
                errs.append(f"missing section '{sec}'")
            elif m.start() < pos:
                errs.append(f"section '{sec}' is out of order")
            else:
                pos = m.start()
        if not re.search(r"^# \S", prose, re.M):
            errs.append("missing '# Title' heading")
    for target in LINK_RE.findall(prose):
        if re.match(r"^(https?:|mailto:|#)", target):
            continue
        path = (s.path / target.split("#")[0]).resolve()
        if not path.exists():
            errs.append(f"broken relative link: {target}")
    for rx, what in BANNED:
        for md in s.path.rglob("*.md"):
            if rx.search(md.read_text(encoding="utf-8")):
                errs.append(f"{md.relative_to(s.path)}: {what}")
    if list(s.path.rglob("__pycache__")):
        errs.append("contains __pycache__ (delete it)")
    return errs


def check_scripts(s) -> list[str]:
    errs = []
    sdir = s.path / "scripts"
    if not sdir.is_dir():
        return errs
    for f in sorted(sdir.iterdir()):
        if f.suffix == ".py":
            cmd = [sys.executable, "-B", str(f), "--help"]
        elif f.suffix in (".mjs", ".js"):
            cmd = ["node", str(f), "--help"]
        else:
            continue
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as e:
            errs.append(f"scripts/{f.name} --help failed: {e}")
            continue
        if r.returncode != 0 or not (r.stdout or r.stderr).strip():
            errs.append(f"scripts/{f.name} --help exited {r.returncode}")
        if f.name not in s.body:
            errs.append(f"scripts/{f.name} is not mentioned in SKILL.md")
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate gamecraft skills.")
    ap.add_argument("--scripts", action="store_true", help="also run shipped scripts with --help")
    ap.add_argument("--json", action="store_true", help="print a JSON report")
    a = ap.parse_args(argv)

    skills = load_skills()
    report, seen = {}, {}
    for s in skills:
        errs = check_skill(s)
        if a.scripts:
            errs += check_scripts(s)
        if s.name in seen:
            errs.append(f"duplicate name, also used by {seen[s.name]}")
        seen.setdefault(s.name, s.rel)
        report[s.rel] = errs
    if ROUTER not in seen:
        report["skills/gamecraft"] = ["router skill is missing"]
    bad = {k: v for k, v in report.items() if v}
    if a.json:
        print(json.dumps({"skills": len(skills), "errors": bad}, indent=2))
    else:
        for k, v in bad.items():
            for e in v:
                print(f"{k}: {e}")
        print(f"{len(skills)} skills checked, {sum(len(v) for v in bad.values())} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
