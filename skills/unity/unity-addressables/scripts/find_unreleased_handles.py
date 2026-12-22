#!/usr/bin/env python3
"""Flag C# files that load through Addressables but never release in the same file.

Heuristic, file-level check:
  * a "load" is a call to Addressables.LoadAssetAsync / LoadAssetsAsync / LoadSceneAsync /
    InstantiateAsync / DownloadDependenciesAsync / LoadResourceLocationsAsync / GetDownloadSizeAsync,
    or AssetReference-style  .LoadAssetAsync( / .InstantiateAsync( / .LoadSceneAsync(  calls in files that
    use Addressables (Object.InstantiateAsync and SceneManager.LoadSceneAsync are ignored);
  * a "release" is Addressables.Release( / ReleaseInstance( / UnloadSceneAsync( / .ReleaseAsset( /
    .ReleaseInstance( / .UnLoadScene( / handle.Release(  or a DownloadDependenciesAsync(..., true) call.

Files with loads and zero releases are reported as SUSPECT; files where loads outnumber releases are
reported as CHECK. Comments and string literals are stripped before matching.

Exit codes: 0 = nothing suspicious, 1 = at least one SUSPECT file, 2 = bad arguments.
Standard library only; no network access.
"""
import argparse
import json
import os
import re
import sys

LOAD_RE = re.compile(
    r"(?:\bAddressables\s*\.\s*(?:LoadAssetAsync|LoadAssetsAsync|LoadSceneAsync|InstantiateAsync|"
    r"DownloadDependenciesAsync|LoadResourceLocationsAsync|GetDownloadSizeAsync)"
    r"|(?<!Object)(?<!SceneManager)\.\s*(?:LoadAssetAsync|InstantiateAsync|LoadSceneAsync))\s*(?:<[^>()]*>)?\s*\(")
ADDRESSABLES_HINT_RE = re.compile(r"\b(?:Addressables|AssetReference\w*|AddressableAssets)\b")
RELEASE_RE = re.compile(
    r"(?:\bAddressables\s*\.\s*(?:Release|ReleaseInstance|UnloadSceneAsync)"
    r"|\.\s*(?:ReleaseAsset|ReleaseInstance|UnLoadScene|Release))\s*(?:<[^>()]*>)?\s*\(")
AUTO_RELEASE_RE = re.compile(r"DownloadDependenciesAsync\s*\([^;]*,\s*true\s*\)")

COMMENT_STRING_RE = re.compile(
    r'//[^\n]*|/\*.*?\*/|@"(?:[^"]|"")*"|\$?"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])\'',
    re.DOTALL)


def strip_comments_and_strings(code):
    def repl(m):
        text = m.group(0)
        # keep newlines so line numbers stay correct
        return "\n" * text.count("\n") if text.startswith(("//", "/*")) else '""'
    return COMMENT_STRING_RE.sub(repl, code)


def line_of(code, index):
    return code.count("\n", 0, index) + 1


def scan_file(path):
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            raw = fh.read()
    except OSError as exc:
        return {"file": path, "error": str(exc)}
    code = strip_comments_and_strings(raw)
    if not ADDRESSABLES_HINT_RE.search(code):
        return None  # member-style calls without any Addressables usage are other APIs (AssetBundle, Object)
    loads = [line_of(code, m.start()) for m in LOAD_RE.finditer(code)]
    if not loads:
        return None
    releases = [line_of(code, m.start()) for m in RELEASE_RE.finditer(code)]
    auto = [line_of(code, m.start()) for m in AUTO_RELEASE_RE.finditer(code)]
    effective_loads = len(loads) - len(auto)
    if effective_loads <= 0:
        return None
    if not releases:
        status = "SUSPECT"
    elif effective_loads > len(releases):
        status = "CHECK"
    else:
        return None
    return {"file": path, "status": status, "load_lines": loads, "release_lines": releases}


def iter_cs_files(paths):
    for p in paths:
        if os.path.isfile(p):
            if p.endswith(".cs"):
                yield p
            continue
        for dirpath, dirnames, filenames in os.walk(p):
            dirnames[:] = sorted(d for d in dirnames
                                 if not d.startswith(".") and d not in ("Library", "Temp", "obj", "Logs"))
            for f in sorted(filenames):
                if f.endswith(".cs"):
                    yield os.path.join(dirpath, f)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Heuristically find C# files with Addressables loads but no matching release.")
    parser.add_argument("paths", nargs="+", help="Files or folders to scan (usually Assets/)")
    parser.add_argument("--json", action="store_true", help="Print results as JSON")
    parser.add_argument("--include-check", action="store_true",
                        help="Exit 1 for CHECK results too (loads outnumber releases), not only SUSPECT")
    args = parser.parse_args(argv)

    missing = [p for p in args.paths if not os.path.exists(p)]
    if missing:
        print("error: path not found: " + ", ".join(missing), file=sys.stderr)
        return 2

    results, scanned = [], 0
    for path in iter_cs_files(args.paths):
        scanned += 1
        r = scan_file(path)
        if r:
            results.append(r)

    if args.json:
        print(json.dumps({"scanned": scanned, "results": results}, indent=2))
    else:
        for r in results:
            if "error" in r:
                print(f"ERROR    {r['file']}: {r['error']}")
                continue
            print(f"{r['status']:<8} {r['file']}")
            print(f"         loads at lines {r['load_lines']}; releases at lines {r['release_lines'] or 'none'}")
        suspects = sum(1 for r in results if r.get("status") == "SUSPECT")
        checks = sum(1 for r in results if r.get("status") == "CHECK")
        print(f"summary: scanned={scanned} suspect={suspects} check={checks}")

    fail = any(r.get("status") == "SUSPECT" or (args.include_check and r.get("status") == "CHECK")
               or "error" in r for r in results)
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
