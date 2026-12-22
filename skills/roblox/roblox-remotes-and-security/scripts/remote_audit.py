#!/usr/bin/env python3
"""Heuristic security audit of Roblox remote usage in .lua/.luau source files.

Flags:
  NO_VALIDATION   OnServerEvent / OnServerInvoke handler that takes arguments but shows no type/range checks
  INVOKE_CLIENT   RemoteFunction:InvokeClient (server can hang on a client that never answers)
  CLIENT_HANDLER  OnServerEvent/OnServerInvoke inside a client script (*.client.lua[u] or LocalScript folder)
  TRUSTED_VALUE   FireServer/InvokeServer passing a value named like coins, damage, price, reward ...
  LOADSTRING      loadstring usage
  NO_RATE_LIMIT   state-changing handler with no visible rate limiting (info level)

Usage:
  python3 remote_audit.py PATH [PATH ...] [--json] [--no-info]

Exit code: 0 = no warnings, 1 = warnings found, 2 = usage/file error.
This is a reviewer aid: read every flagged handler; a clean run is not proof of safety.
"""
import argparse
import json
import os
import re
import sys

VALIDATION_HINTS = re.compile(
    r"\btypeof\s*\(|\btype\s*\(|\bGuard\.|\bassert\s*\(|\btonumber\s*\(|\bt\.[a-zA-Z]+\s*\(|"
    r":IsA\s*\(|:IsDescendantOf\s*\(|\bvalidate[A-Za-z]*\s*\(|\bcheck[A-Z][A-Za-z]*\s*\(|~=\s*\w+\s*then\s*return")
RATE_HINTS = re.compile(r"(?i)rate|limit|cooldown|throttle|debounce|lastFire|os\.clock\s*\(")
TRUSTED_NAMES = re.compile(r"(?i)\b(coins?|cash|money|gold|gems?|currency|price|cost|damage|dmg|reward|xp|"
                           r"exp|level|health|amount|balance|points?|score)\b")

HANDLER_RE = re.compile(
    r"\.OnServerEvent\s*:\s*Connect\s*\(\s*(?:function\s*\(([^)]*)\)|([A-Za-z_][\w.]*)\s*\))"
    r"|\.OnServerInvoke\s*=\s*(?:function\s*\(([^)]*)\)|([A-Za-z_][\w.]*))")
FIRE_RE = re.compile(r":\s*(FireServer|InvokeServer)\s*\(([^)]*)\)")
INVOKE_CLIENT_RE = re.compile(r":\s*InvokeClient\s*\(")
LOADSTRING_RE = re.compile(r"\bloadstring\s*\(")

TOKEN_RE = re.compile(r"--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|"
                      r"`(?:\\.|[^`\\])*`|\b(function|do|then|repeat|end|until)\b", re.S)


def strip_strings_and_comments(src):
    """Replace comments and string literals with spaces of equal length (keeps offsets and line numbers)."""
    def repl(m):
        if m.group(3):
            return m.group(0)
        return re.sub(r"[^\n]", " ", m.group(0))
    return TOKEN_RE.sub(repl, src)


EXPR_PREFIX_RE = re.compile(r"(=|\(|,|\{|\[|\breturn|\band|\bor|\bnot|\.\.|[-+*/%^<>~])\s*$")


def block_end(code, start):
    """Given index just after a 'function(...)' header, return index of its matching 'end'.

    Openers: function, do (for/while bodies), repeat, and statement 'if'. Luau if-expressions
    ('x = if a then b else c') have no 'end' and are skipped when 'if' follows an operator or keyword
    that expects a value.
    """
    depth = 1
    for m in re.finditer(r"\b(function|do|repeat|if|end|until)\b", code[start:]):
        word = m.group(1)
        if word == "if":
            before = code[max(start, start + m.start() - 40):start + m.start()]
            # 'then'/'else' before 'if' on the same logical spot means a nested statement only when followed
            # by a newline; treat 'then if'/'else if' on one line as statements too (rare in practice).
            stripped = before.rstrip()
            if stripped.endswith(("then", "else", "do")) or not EXPR_PREFIX_RE.search(before):
                depth += 1
            continue
        if word in ("function", "do", "repeat"):
            depth += 1
        elif word in ("end", "until"):
            depth -= 1
            if depth == 0:
                return start + m.start()
    return len(code)


def find_function_body(code, name):
    simple = name.split(".")[-1]
    pat = re.compile(r"(?:local\s+)?function\s+(?:[\w.:]*[.:])?" + re.escape(simple) + r"\s*\(([^)]*)\)")
    m = pat.search(code)
    if not m:
        pat2 = re.compile(r"(?:local\s+)?" + re.escape(simple) + r"\s*=\s*function\s*\(([^)]*)\)")
        m = pat2.search(code)
    if not m:
        return None, None
    end = block_end(code, m.end())
    return m.group(1), code[m.end():end]


def is_client_file(path):
    p = path.replace("\\", "/").lower()
    return p.endswith((".client.lua", ".client.luau")) or "/starterplayerscripts/" in p or "/startergui/" in p


def line_of(code, idx):
    return code.count("\n", 0, idx) + 1


def audit_file(path):
    findings = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    code = strip_strings_and_comments(raw)
    client = is_client_file(path)

    for m in HANDLER_RE.finditer(code):
        line = line_of(code, m.start())
        params = m.group(1) if m.group(1) is not None else m.group(3)
        ref = m.group(2) or m.group(4)
        body = None
        if params is not None:
            body = code[m.end():block_end(code, m.end())]
        elif ref:
            params, body = find_function_body(code, ref)
        if client:
            findings.append(("warning", "CLIENT_HANDLER", line,
                             "server-side remote handler in a client script; it will never run"))
        if body is None:
            findings.append(("info", "UNRESOLVED", line, f"could not find handler body for '{ref}'; review manually"))
            continue
        names = [p.strip().split(":")[0].strip() for p in (params or "").split(",") if p.strip()]
        client_args = names[1:]  # first is the player injected by the engine
        if client_args and client_args != ["..."] and not VALIDATION_HINTS.search(body):
            findings.append(("warning", "NO_VALIDATION", line,
                             f"handler args {client_args} used without visible type/range checks"))
        elif client_args == ["..."] and not VALIDATION_HINTS.search(body):
            findings.append(("warning", "NO_VALIDATION", line, "vararg handler without visible checks"))
        if ".OnServerEvent" in m.group(0) and not RATE_HINTS.search(body):
            findings.append(("info", "NO_RATE_LIMIT", line, "no visible rate limit or cooldown in handler"))

    for m in INVOKE_CLIENT_RE.finditer(code):
        findings.append(("warning", "INVOKE_CLIENT", line_of(code, m.start()),
                         "InvokeClient can yield forever; use RemoteEvents both ways"))
    for m in FIRE_RE.finditer(code):
        args = m.group(2)
        hit = TRUSTED_NAMES.search(args)
        if hit:
            findings.append(("warning", "TRUSTED_VALUE", line_of(code, m.start()),
                             f"{m.group(1)} sends '{hit.group(1)}'; the server should compute this, not trust it"))
    for m in LOADSTRING_RE.finditer(code):
        findings.append(("warning", "LOADSTRING", line_of(code, m.start()), "loadstring runs arbitrary code"))
    return findings


def iter_files(paths):
    for p in paths:
        if os.path.isfile(p):
            yield p
        elif os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "Packages", "DevPackages")]
                for fn in sorted(files):
                    if fn.endswith((".lua", ".luau")):
                        yield os.path.join(root, fn)
        else:
            raise FileNotFoundError(p)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Heuristic audit of Roblox remote handlers in .lua/.luau files.")
    ap.add_argument("paths", nargs="+", help="files or folders to scan (Packages/ folders are skipped)")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--no-info", action="store_true", help="hide info-level findings")
    a = ap.parse_args(argv)

    results = {}
    try:
        for path in iter_files(a.paths):
            f = audit_file(path)
            if a.no_info:
                f = [x for x in f if x[0] != "info"]
            if f:
                results[path] = f
    except FileNotFoundError as exc:
        print(f"error: path not found: {exc}", file=sys.stderr)
        return 2

    warnings = sum(1 for f in results.values() for x in f if x[0] == "warning")
    if a.json:
        print(json.dumps({p: [dict(level=l, code=c, line=n, message=msg) for (l, c, n, msg) in f]
                          for p, f in results.items()}, indent=2))
    else:
        for path, f in results.items():
            for level, code, line, msg in sorted(f, key=lambda x: x[2]):
                print(f"{path}:{line}: {level.upper()} {code}: {msg}")
        print(f"\n{warnings} warning(s) in {len(results)} file(s).")
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
