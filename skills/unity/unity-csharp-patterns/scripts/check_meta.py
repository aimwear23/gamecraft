#!/usr/bin/env python3
"""Check a Unity project's .meta files: missing, orphaned and duplicate GUIDs.

Scans Assets/ (and any embedded packages under Packages/<name>/ that are folders,
not manifest entries). Unity ignores hidden files and folders, names ending in '~',
and files with extensions such as .tmp; those are skipped here too.

Exit codes: 0 = clean, 1 = problems found, 2 = bad arguments / not a Unity project.
Uses only the Python standard library and never touches the network.
"""
import argparse
import os
import re
import sys
import uuid

GUID_RE = re.compile(r"^guid:\s*([0-9a-fA-F]{32})\s*$", re.MULTILINE)
IGNORED_EXTENSIONS = {".tmp"}


def is_ignored(name):
    """Mirror Unity's import rules for names it never imports."""
    if name.startswith("."):
        return True
    if name.endswith("~"):
        return True
    if name.lower() == "cvs":
        return True
    if os.path.splitext(name)[1].lower() in IGNORED_EXTENSIONS:
        return True
    return False


def scan_roots(project):
    roots = []
    assets = os.path.join(project, "Assets")
    if os.path.isdir(assets):
        roots.append(assets)
    packages = os.path.join(project, "Packages")
    if os.path.isdir(packages):
        for entry in sorted(os.listdir(packages)):
            full = os.path.join(packages, entry)
            if os.path.isdir(full) and not is_ignored(entry) and os.path.isfile(os.path.join(full, "package.json")):
                roots.append(full)
    return roots


def walk(root):
    """Yield (path, is_dir) for every importable item below root (root itself excluded)."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not is_ignored(d))
        for d in dirnames:
            yield os.path.join(dirpath, d), True
        for f in sorted(filenames):
            if is_ignored(f) or f.endswith(".meta"):
                continue
            yield os.path.join(dirpath, f), False


def read_guid(meta_path):
    try:
        with open(meta_path, "r", encoding="utf-8", errors="replace") as fh:
            match = GUID_RE.search(fh.read(4096))
    except OSError:
        return None
    return match.group(1).lower() if match else None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Report Unity assets without .meta files, orphan .meta files and duplicate GUIDs.")
    parser.add_argument("project", help="Path to the Unity project root (the folder that contains Assets/)")
    parser.add_argument("--create-missing", action="store_true",
                        help="Write a minimal .meta (fileFormatVersion + new random guid) for each asset that has none. "
                             "Only for NEW files with the editor closed; restore moved files' .meta from version control.")
    parser.add_argument("--quiet", action="store_true", help="Print only the summary line")
    args = parser.parse_args(argv)

    project = os.path.abspath(args.project)
    if not os.path.isdir(os.path.join(project, "Assets")):
        print(f"error: {project} has no Assets/ folder; is this a Unity project root?", file=sys.stderr)
        return 2

    missing, orphans, unreadable = [], [], []
    guids = {}
    for root in scan_roots(project):
        importable = set()
        for path, _is_dir in walk(root):
            importable.add(path)
            meta = path + ".meta"
            if not os.path.isfile(meta):
                missing.append(path)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not is_ignored(d)]
            for f in filenames:
                if not f.endswith(".meta") or f.startswith("."):
                    continue
                meta = os.path.join(dirpath, f)
                asset = meta[:-5]
                if asset not in importable:
                    orphans.append(meta)
                    continue
                guid = read_guid(meta)
                if guid is None:
                    unreadable.append(meta)
                else:
                    guids.setdefault(guid, []).append(meta)

    duplicates = {g: paths for g, paths in guids.items() if len(paths) > 1}

    created = []
    if args.create_missing:
        for path in missing:
            meta = path + ".meta"
            body = "fileFormatVersion: 2\nguid: %s\n" % uuid.uuid4().hex
            if os.path.isdir(path):
                body += "folderAsset: yes\n"
            with open(meta, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
            created.append(meta)

    rel = lambda p: os.path.relpath(p, project)
    if not args.quiet:
        for path in missing:
            tag = "created" if args.create_missing else "missing"
            print(f"[{tag}] {rel(path)}.meta")
        for meta in orphans:
            print(f"[orphan]  {rel(meta)}  (asset not found; delete it or restore the asset)")
        for meta in unreadable:
            print(f"[no-guid] {rel(meta)}")
        for guid, paths in sorted(duplicates.items()):
            print(f"[dup-guid] {guid}")
            for p in paths:
                print(f"    {rel(p)}")

    remaining_missing = 0 if args.create_missing else len(missing)
    problems = remaining_missing + len(orphans) + len(unreadable) + len(duplicates)
    print(f"summary: missing={len(missing)} created={len(created)} orphan={len(orphans)} "
          f"no_guid={len(unreadable)} duplicate_guids={len(duplicates)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
