#!/usr/bin/env python3
"""Summarise an Unreal AutomationTool / cook / UBT log: count errors and warnings, show the first unique errors
grouped by stage, and print known causes.

Usage:
  python3 uat_log_scan.py LOGFILE [--max N] [--warnings]

Exit code: 0 = no errors found, 1 = errors found, 2 = file problem.
"""
import argparse
import re
import sys
from collections import OrderedDict

ERROR_RE = re.compile(r"(\berror\b\s*[A-Z]{1,3}\d{3,5}\b|\bError:|: error:|\bERROR:|Fatal error|"
                      r"unresolved external symbol|undefined reference to|BUILD FAILED|AutomationException|ExitCode=[1-9])",
                      re.IGNORECASE)
WARNING_RE = re.compile(r"(\bWarning:|: warning\b|\bwarning\s+C\d{4})", re.IGNORECASE)
# Lines that look like errors but are not.
FALSE_POSITIVE_RE = re.compile(r"(Error: 0|errors: 0|0 error\(s\)|Success - 0 error|with 0 errors|"
                               r"bUseErrorTolerant|LogInit: Display)", re.IGNORECASE)

STAGE_RULES = [
    ("build", re.compile(r"(UnrealBuildTool|UBT|\.cpp\(|\.h\(|error C\d{4}|unresolved external|LNK\d{4}|clang|"
                         r"undefined reference|Live Coding)", re.IGNORECASE)),
    ("cook", re.compile(r"(LogCook|Cook|LogBlueprint|LogLinker|LogShaderCompilers|LogMaterial|LogSavePackage)",
                        re.IGNORECASE)),
    ("stage", re.compile(r"(Stage|Staging|Pak|IoStore|UnrealPak|Copying|receipt)", re.IGNORECASE)),
    ("archive", re.compile(r"(Archive|archivedirectory)", re.IGNORECASE)),
]

HINTS = [
    (re.compile(r"Live Coding", re.I), "Close the editor (or disable Live Coding) before a command-line build."),
    (re.compile(r"unresolved external symbol|undefined reference|LNK2019|LNK2001", re.I),
     "Missing module in .Build.cs or missing <MODULE>_API export macro."),
    (re.compile(r"Unable to find package|Missing import|Failed to load .* referenced by", re.I),
     "A referenced asset was moved or deleted: fix up redirectors and resave referencing assets."),
    (re.compile(r"LogBlueprint.*Error|Blueprint.*(compile|Compile)", re.I),
     "A Blueprint fails to compile: open it in the editor, fix, compile, save."),
    (re.compile(r"WITH_EDITOR|UnrealEd|EditorSubsystem|Editor module", re.I),
     "Editor-only code or module in a runtime target: guard with #if WITH_EDITOR or set module Type correctly."),
    (re.compile(r"SDK|Turnkey|NDK|AutoSDK", re.I),
     "Platform SDK problem: run RunUAT Turnkey -command=VerifySdk -platform=<Platform>."),
    (re.compile(r"Missing receipt|Couldn't find target rules|receipt", re.I),
     "Build stage did not produce this target/config: build it first or check -clientconfig/-platform."),
    (re.compile(r"out of memory|Out of memory|bad_alloc", re.I),
     "Out of memory: reduce parallel cook/compile workers or add RAM/pagefile."),
    (re.compile(r"Shader.*(fail|error)|ShaderCompile", re.I),
     "Shader compile error: check the named material; clear DDC for it if it compiles in editor."),
]


def classify(line, last_stage):
    for name, rx in STAGE_RULES:
        if rx.search(line):
            return name
    return last_stage or "other"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Summarise errors and warnings in an Unreal UAT/cook/UBT log.")
    ap.add_argument("logfile")
    ap.add_argument("--max", type=int, default=15, help="unique errors to print per stage (default 15)")
    ap.add_argument("--warnings", action="store_true", help="also list unique warnings")
    a = ap.parse_args(argv)

    try:
        with open(a.logfile, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        print(f"error: cannot read {a.logfile}: {exc}", file=sys.stderr)
        return 2

    errors = OrderedDict()     # stage -> OrderedDict(normalized -> (lineno, text, count))
    warnings = OrderedDict()
    stage = None
    n_err = n_warn = 0
    first_error = None
    for i, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line:
            continue
        stage = classify(line, stage) if any(rx.search(line) for _, rx in STAGE_RULES) else stage
        if FALSE_POSITIVE_RE.search(line):
            continue
        bucket = None
        if ERROR_RE.search(line):
            n_err += 1
            bucket = errors
            if first_error is None:
                first_error = (i, line)
        elif WARNING_RE.search(line):
            n_warn += 1
            bucket = warnings
        if bucket is None:
            continue
        key = re.sub(r"\[\d{4}\.\d{2}\.\d{2}-[^\]]*\]|\[\s*\d+\]|\d+", "#", line)[:300]
        st = bucket.setdefault(stage or "other", OrderedDict())
        if key in st:
            ln, txt, c = st[key]
            st[key] = (ln, txt, c + 1)
        else:
            st[key] = (i, line, 1)

    print(f"Log: {a.logfile}  ({len(lines)} lines)")
    print(f"Errors: {n_err}   Warnings: {n_warn}")
    if first_error:
        print(f"First error (line {first_error[0]}): {first_error[1][:300]}")
    for st, entries in errors.items():
        print(f"\n[{st}] {len(entries)} unique error(s)")
        for _key, (ln, txt, c) in list(entries.items())[:a.max]:
            times = f" (x{c})" if c > 1 else ""
            print(f"  line {ln}{times}: {txt[:300]}")
    if a.warnings:
        for st, entries in warnings.items():
            print(f"\n[{st}] {len(entries)} unique warning(s)")
            for _key, (ln, txt, c) in list(entries.items())[:a.max]:
                times = f" (x{c})" if c > 1 else ""
                print(f"  line {ln}{times}: {txt[:300]}")

    shown = set()
    all_error_text = "\n".join(t for e in errors.values() for (_l, t, _c) in e.values())
    for rx, hint in HINTS:
        if rx.search(all_error_text) and hint not in shown:
            if not shown:
                print("\nLikely causes:")
            shown.add(hint)
            print(f"  - {hint}")
    return 1 if n_err else 0


if __name__ == "__main__":
    sys.exit(main())
