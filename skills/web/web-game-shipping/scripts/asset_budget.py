#!/usr/bin/env python3
"""Audit a built web game folder (e.g. dist/) before uploading it.

Reports size per category with gzip estimates for text-like files, the largest files, and shipping problems:
over-budget files, WAV/uncompressed audio, huge PNGs, source maps, absolute "/..." URLs in HTML (break on
itch.io and GitHub Pages project sites), and itch.io HTML5 limits (1000 files, 500 MB total, 200 MB per file,
240-character paths). Standard library only; never touches the network.

Exit codes: 0 = ok, 1 = budget exceeded or blocking problem, 2 = folder not found.
"""
import argparse
import gzip
import json
import os
import re
import sys

CATEGORIES = {
    "code": {".js", ".mjs", ".cjs", ".wasm"},
    "html/css": {".html", ".htm", ".css"},
    "data": {".json", ".xml", ".txt", ".csv", ".tmj", ".tsj", ".fnt", ".atlas"},
    "images": {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".svg", ".ktx2", ".basis"},
    "audio": {".ogg", ".mp3", ".m4a", ".aac", ".opus", ".webm", ".wav", ".flac"},
    "models": {".glb", ".gltf", ".bin", ".fbx", ".obj"},
    "fonts": {".woff", ".woff2", ".ttf", ".otf"},
    "video": {".mp4", ".webm"},
}
COMPRESSIBLE = {".js", ".mjs", ".cjs", ".wasm", ".html", ".htm", ".css", ".json", ".xml", ".txt", ".csv", ".svg",
                ".tmj", ".tsj", ".fnt", ".atlas", ".gltf", ".bin", ".obj", ".ttf", ".otf"}
ITCH_MAX_FILES = 1000
ITCH_MAX_TOTAL = 500 * 1024 * 1024
ITCH_MAX_FILE = 200 * 1024 * 1024
ITCH_MAX_PATH = 240


def category(ext):
    for name, exts in CATEGORIES.items():
        if ext in exts:
            return name
    return "other"


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def gzip_size(path):
    with open(path, "rb") as fh:
        return len(gzip.compress(fh.read(), compresslevel=9))


def audit(root, max_file_mb, max_total_mb, max_initial_mb, check_itch):
    files = []
    for dirpath, _, names in os.walk(root):
        for n in names:
            full = os.path.join(dirpath, n)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            ext = os.path.splitext(n)[1].lower()
            size = os.path.getsize(full)
            gz = gzip_size(full) if ext in COMPRESSIBLE else size
            files.append({"path": rel, "ext": ext, "bytes": size, "gzipBytes": gz, "category": category(ext)})

    problems, warnings = [], []
    total = sum(f["bytes"] for f in files)
    total_gz = sum(f["gzipBytes"] for f in files)

    by_cat = {}
    for f in files:
        c = by_cat.setdefault(f["category"], {"files": 0, "bytes": 0, "gzipBytes": 0})
        c["files"] += 1
        c["bytes"] += f["bytes"]
        c["gzipBytes"] += f["gzipBytes"]

    if not any(f["path"] == "index.html" for f in files):
        problems.append("No index.html at the folder root (itch.io and static hosts need it there).")

    for f in files:
        if max_file_mb and f["bytes"] > max_file_mb * 1048576:
            problems.append(f"{f['path']} is {human(f['bytes'])} (> {max_file_mb} MB per-file budget).")
        if f["ext"] in (".wav", ".flac"):
            warnings.append(f"{f['path']}: uncompressed/lossless audio ({human(f['bytes'])}). "
                            "Ship .ogg/.m4a/.mp3 instead.")
        if f["ext"] == ".png" and f["bytes"] > 1048576:
            warnings.append(f"{f['path']}: PNG over 1 MB. Consider WebP/AVIF for photos or KTX2 for 3D textures.")
        if f["ext"] == ".map":
            warnings.append(f"{f['path']}: source map shipped (exposes source, adds size). "
                            "Disable build.sourcemap or delete before upload unless intended.")
        if f["ext"] in (".fbx", ".obj"):
            warnings.append(f"{f['path']}: {f['ext']} model in a web build. Convert to compressed .glb.")
        if f["ext"] == ".gltf":
            warnings.append(f"{f['path']}: text .gltf. A single binary .glb loads with fewer requests.")

    initial = 0
    for f in files:
        if f["path"].endswith(".html"):
            with open(os.path.join(root, f["path"]), "r", encoding="utf-8", errors="replace") as fh:
                html = fh.read()
            for m in re.finditer(r'(?:src|href)\s*=\s*["\'](/[^/"\'][^"\']*)["\']', html):
                problems.append(f"{f['path']}: absolute URL '{m.group(1)}' breaks when hosted in a subfolder "
                                "(itch.io, GitHub Pages project sites). Use a relative base (Vite: base: './').")
            if f["path"] == "index.html":
                for m in re.finditer(r'(?:src|href)\s*=\s*["\']\.?/?([^"\':#?]+)["\']', html):
                    ref = m.group(1)
                    match = next((x for x in files if x["path"] == ref), None)
                    if match:
                        initial += match["gzipBytes"]
                    elif not ref.startswith(("http", "data", "mailto")) and any(
                            x["path"].lower() == ref.lower() for x in files):
                        problems.append(f"index.html references '{ref}' but the file differs in letter case; "
                                        "hosts are case-sensitive.")
                initial += f["gzipBytes"]

    if max_total_mb and total > max_total_mb * 1048576:
        problems.append(f"Total size {human(total)} exceeds the {max_total_mb} MB budget.")
    if max_initial_mb and initial > max_initial_mb * 1048576:
        problems.append(f"Files linked directly from index.html are {human(initial)} gzipped "
                        f"(> {max_initial_mb} MB first-load budget).")

    if check_itch:
        if len(files) > ITCH_MAX_FILES:
            problems.append(f"{len(files)} files: itch.io allows at most {ITCH_MAX_FILES}. Pack sprites into atlases.")
        if total > ITCH_MAX_TOTAL:
            problems.append(f"Total {human(total)}: itch.io allows at most 500 MB extracted.")
        for f in files:
            if f["bytes"] > ITCH_MAX_FILE:
                problems.append(f"{f['path']}: itch.io allows at most 200 MB per file.")
            if len(f["path"]) > ITCH_MAX_PATH:
                problems.append(f"{f['path'][:60]}...: path longer than {ITCH_MAX_PATH} characters (itch.io limit).")

    files.sort(key=lambda f: f["bytes"], reverse=True)
    return {"root": root, "files": len(files), "bytes": total, "gzipBytes": total_gz,
            "initialGzipBytes": initial, "byCategory": by_cat, "largest": files[:15],
            "problems": problems, "warnings": warnings}


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Audit a built web game folder (sizes, gzip estimates, itch.io limits, absolute URLs, "
                    "audio/image format problems). Exit 1 if a budget or hard limit is exceeded.")
    ap.add_argument("folder", help="build output folder, e.g. dist")
    ap.add_argument("--max-file-mb", type=float, default=None, help="fail if any single file is larger")
    ap.add_argument("--max-total-mb", type=float, default=None, help="fail if the whole folder is larger")
    ap.add_argument("--max-initial-mb", type=float, default=None,
                    help="fail if files linked from index.html (gzipped) exceed this")
    ap.add_argument("--no-itch", action="store_true", help="skip itch.io HTML5 limit checks")
    ap.add_argument("--top", type=int, default=10, help="how many largest files to list (default 10)")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.folder):
        print(f"error: {args.folder} is not a folder (run your build first, e.g. npm run build)", file=sys.stderr)
        return 2

    r = audit(args.folder, args.max_file_mb, args.max_total_mb, args.max_initial_mb, not args.no_itch)
    if args.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"{r['root']}: {r['files']} files, {human(r['bytes'])} on disk, ~{human(r['gzipBytes'])} over the wire "
              f"(gzip estimate), first load ~{human(r['initialGzipBytes'])}")
        for name, c in sorted(r["byCategory"].items(), key=lambda kv: -kv[1]["bytes"]):
            print(f"  {name:<9} {c['files']:>5} files  {human(c['bytes']):>9}  (~{human(c['gzipBytes'])} gzip)")
        print("Largest files:")
        for f in r["largest"][:args.top]:
            print(f"  {human(f['bytes']):>9}  {f['path']}")
        for w in r["warnings"]:
            print(f"WARN  {w}")
        for p in r["problems"]:
            print(f"FAIL  {p}")
        print(f"{len(r['problems'])} problem(s), {len(r['warnings'])} warning(s)")
    return 1 if r["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
