#!/usr/bin/env python3
"""Fill in the precache list and build version of a service worker inside a built web game folder.

Run after the production build. It reads <folder>/sw.js (copied from public/sw.js), replaces the placeholders
`__BUILD_VERSION__` and `__PRECACHE_LIST__` with a content hash of the build and the list of files to cache, and
writes it back. A changed build gives a changed sw.js, so browsers install the update.

Standard library only; never touches the network.
Exit codes: 0 = written, 1 = placeholders missing or nothing to cache, 2 = folder or sw.js not found.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import sys

DEFAULT_EXCLUDE = ["sw.js", "*.map", ".DS_Store", "Thumbs.db"]


def collect(root, excludes):
    out = []
    for dirpath, dirnames, names in os.walk(root):
        dirnames.sort()
        for n in sorted(names):
            rel = os.path.relpath(os.path.join(dirpath, n), root).replace(os.sep, "/")
            if any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(n, pat) for pat in excludes):
                continue
            out.append(rel)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Inject a precache file list and content-hash version into <folder>/sw.js "
                    "(placeholders __BUILD_VERSION__ and __PRECACHE_LIST__).")
    ap.add_argument("folder", help="build output folder containing sw.js, e.g. dist")
    ap.add_argument("--exclude", action="append", default=[],
                    help="glob of files not to precache (repeatable), e.g. --exclude 'music/*'")
    ap.add_argument("--dry-run", action="store_true", help="print the list and version, do not write sw.js")
    args = ap.parse_args(argv)

    sw_path = os.path.join(args.folder, "sw.js")
    if not os.path.isdir(args.folder) or not os.path.isfile(sw_path):
        print(f"error: {sw_path} not found (put sw.js in public/ and build first)", file=sys.stderr)
        return 2

    with open(sw_path, "r", encoding="utf-8") as fh:
        sw = fh.read()
    if "__BUILD_VERSION__" not in sw or "__PRECACHE_LIST__" not in sw:
        print("error: sw.js has no __BUILD_VERSION__ / __PRECACHE_LIST__ placeholders "
              "(already processed, or wrong file)", file=sys.stderr)
        return 1

    files = collect(args.folder, DEFAULT_EXCLUDE + args.exclude)
    if not files:
        print("error: nothing to precache", file=sys.stderr)
        return 1

    digest = hashlib.sha256()
    total = 0
    for rel in files:
        with open(os.path.join(args.folder, rel), "rb") as fh:
            data = fh.read()
        total += len(data)
        digest.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(data).digest())
    version = digest.hexdigest()[:12]
    urls = ["./" + rel for rel in files]

    print(f"version {version}: {len(urls)} files, {total / 1048576:.1f} MB to precache")
    if total > 50 * 1048576:
        print("warning: over 50 MB precache; first visit downloads all of it. Exclude optional content.")
    if args.dry_run:
        for u in urls:
            print("  " + u)
        return 0

    sw = sw.replace("__BUILD_VERSION__", version).replace("__PRECACHE_LIST__", json.dumps(urls, indent=2))
    with open(sw_path, "w", encoding="utf-8") as fh:
        fh.write(sw)
    print(f"wrote {sw_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
