#!/usr/bin/env python3
"""Summarise the build report that Unity writes to the Editor log after a player build.

Reads the LAST "Build Report" block in the log (a log can hold several builds), and prints:
  * uncompressed usage by category (Textures, Meshes, Sounds, Shaders, Scripts, ...),
  * complete build size,
  * the largest assets listed under "Used Assets and files ...",
  * compile errors (error CSxxxx) and build failure markers found anywhere in the log.

Exit codes:
  0  report parsed, no failure markers, size within --max-mb (if given)
  1  build failed, compile errors found, no build report found, or size over --max-mb
  2  bad arguments / unreadable file
Standard library only; no network access.
"""
import argparse
import json
import re
import sys

UNIT = {"b": 1.0 / (1024 * 1024), "kb": 1.0 / 1024, "mb": 1.0, "gb": 1024.0}
SIZE = r"(\d+(?:\.\d+)?)\s*(b|kb|mb|gb)"

REPORT_START_RE = re.compile(r"^\s*Build Report\s*$", re.MULTILINE)
CATEGORY_RE = re.compile(r"^\s*([A-Za-z][A-Za-z ]*?)\s{2,}" + SIZE + r"\s+(\d+(?:\.\d+)?)%", re.IGNORECASE)
COMPLETE_RE = re.compile(r"^\s*Complete build size\s+" + SIZE, re.IGNORECASE)
ASSET_RE = re.compile(r"^\s*" + SIZE + r"\s+(\d+(?:\.\d+)?)%\s+(.+?)\s*$", re.IGNORECASE)
COMPILE_ERROR_RE = re.compile(r"^(.*?\(\d+,\d+\)): error (CS\d{4}): (.*)$", re.MULTILINE)
FAIL_MARKERS = [
    re.compile(r"Build completed with a result of 'Failed'"),
    re.compile(r"Build Finished, Result: Failure"),
    re.compile(r"Error building Player"),
    re.compile(r"BuildFailedException"),
    re.compile(r"Scripts have compiler errors"),
]
SUCCESS_MARKERS = [
    re.compile(r"Build completed with a result of 'Succeeded'"),
    re.compile(r"Build Finished, Result: Success"),
]


def to_mb(value, unit):
    return float(value) * UNIT[unit.lower()]


def parse_report(text):
    starts = [m.end() for m in REPORT_START_RE.finditer(text)]
    if not starts:
        return None
    block = text[starts[-1]:]
    categories, assets = [], []
    complete_mb = None
    total_user_mb = None
    in_assets = False
    for line in block.splitlines():
        if line.strip().startswith("----"):
            if in_assets or assets:
                break
            continue
        if line.lower().startswith("used assets") or "sorted by uncompressed size" in line.lower():
            in_assets = True
            continue
        if not in_assets:
            m = COMPLETE_RE.match(line)
            if m:
                complete_mb = to_mb(m.group(1), m.group(2))
                continue
            m = CATEGORY_RE.match(line)
            if m and m.group(1).strip().lower() == "total user assets":
                total_user_mb = to_mb(m.group(2), m.group(3))
                continue
            if m:
                categories.append({"category": m.group(1).strip(), "mb": round(to_mb(m.group(2), m.group(3)), 3),
                                   "percent": float(m.group(4))})
        else:
            m = ASSET_RE.match(line)
            if m:
                assets.append({"path": m.group(4), "mb": round(to_mb(m.group(1), m.group(2)), 3),
                               "percent": float(m.group(3))})
            elif line.strip() and assets:
                break  # end of the asset list
    return {"categories": categories, "total_user_assets_mb": total_user_mb,
            "complete_build_mb": complete_mb, "assets": assets}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Summarise the Unity build report from an Editor log.")
    parser.add_argument("log", help="Path to the Editor log (the file given to -logFile, or Logs/Editor.log)")
    parser.add_argument("--top", type=int, default=20, help="How many of the largest assets to print (default 20)")
    parser.add_argument("--max-mb", type=float, default=None,
                        help="Fail (exit 1) when the complete build size is larger than this many MB")
    parser.add_argument("--json", action="store_true", help="Print a JSON object instead of text")
    args = parser.parse_args(argv)
    if args.top < 0:
        parser.error("--top must be >= 0")

    try:
        with open(args.log, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        print(f"error: cannot read {args.log}: {exc}", file=sys.stderr)
        return 2

    report = parse_report(text)
    compile_errors = [{"where": m.group(1), "code": m.group(2), "message": m.group(3).strip()}
                      for m in COMPILE_ERROR_RE.finditer(text)]
    # de-duplicate: Unity repeats compile errors several times
    seen, unique_errors = set(), []
    for e in compile_errors:
        key = (e["where"], e["code"])
        if key not in seen:
            seen.add(key)
            unique_errors.append(e)
    failed = any(p.search(text) for p in FAIL_MARKERS)
    succeeded = any(p.search(text) for p in SUCCESS_MARKERS)

    problems = []
    if report is None:
        problems.append("no 'Build Report' block found (did the build reach the packaging step?)")
    if failed:
        problems.append("build failure marker found in log")
    if unique_errors:
        problems.append(f"{len(unique_errors)} compile error(s)")
    over = (report is not None and args.max_mb is not None and report["complete_build_mb"] is not None
            and report["complete_build_mb"] > args.max_mb)
    if over:
        problems.append(f"complete build size {report['complete_build_mb']:.1f} MB exceeds --max-mb {args.max_mb}")

    if args.json:
        out = {"report": report, "compile_errors": unique_errors, "failed_marker": failed,
               "succeeded_marker": succeeded, "problems": problems}
        if report:
            out["report"] = dict(report, assets=report["assets"][:args.top])
        print(json.dumps(out, indent=2))
    else:
        if report:
            print("Uncompressed usage by category:")
            for c in sorted(report["categories"], key=lambda c: -c["mb"]):
                print(f"  {c['category']:<20} {c['mb']:>10.2f} MB  {c['percent']:>5.1f}%")
            if report["total_user_assets_mb"] is not None:
                print(f"Total user assets:   {report['total_user_assets_mb']:.2f} MB")
            if report["complete_build_mb"] is not None:
                print(f"Complete build size: {report['complete_build_mb']:.2f} MB")
            if report["assets"] and args.top:
                print(f"Largest assets (top {min(args.top, len(report['assets']))}):")
                for a in report["assets"][:args.top]:
                    print(f"  {a['mb']:>9.2f} MB  {a['percent']:>5.1f}%  {a['path']}")
        for e in unique_errors[:20]:
            print(f"compile error {e['code']} at {e['where']}: {e['message']}")
        print("result: " + ("FAIL - " + "; ".join(problems) if problems else
                            "OK" + (" (success marker found)" if succeeded else "")))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
