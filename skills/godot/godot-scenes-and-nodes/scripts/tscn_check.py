#!/usr/bin/env python3
"""Check Godot 4 .tscn/.tres files for broken references.

Finds:
  missing-path     ext_resource path points to a file that does not exist
  uid-mismatch     ext_resource uid belongs to a different file than its path (Godot loads the uid target)
  unknown-uid      ext_resource uid is not known anywhere in the project (Godot falls back to the path)
  undefined-id     ExtResource("x") / SubResource("x") used but never declared in the file
  duplicate-id     two ext_resource or sub_resource entries share an id
  duplicate-uid    two files claim the same uid://
  bad-parent       [node parent="..."] refers to a node not declared above it
  bad-connection   [connection] from/to a node path that is not in the scene

With --fix, rewrites missing-path entries whose uid resolves to an existing file (path := uid target)
and drops stale uid attributes from uid-mismatch entries whose path exists. Use version control.

Exit codes: 0 clean, 1 problems found, 2 usage error. Standard library only.
"""
import argparse
import os
import re
import sys

SKIP_DIRS = {".godot", ".import", ".git"}
HEADER_UID = re.compile(r'^\[gd_(?:scene|resource)\b[^\]]*\buid="(uid://[^"]+)"')
EXT_RES = re.compile(r'^\[ext_resource\b(?P<attrs>[^\]]*)\]\s*$')
SUB_RES = re.compile(r'^\[sub_resource\b[^\]]*\bid="(?P<id>[^"]+)"')
# Attributes may hold arrays, e.g. groups=["enemies"], so match up to the last bracket on the line.
NODE = re.compile(r'^\[node\b(?P<attrs>.*)\]\s*$')
CONN = re.compile(r'^\[connection\b(?P<attrs>.*)\]\s*$')
ATTR = re.compile(r'(\w+)=(?:"((?:[^"\\]|\\.)*)"|(\S+))')
REF = re.compile(r'\b(ExtResource|SubResource)\(\s*"([^"]+)"\s*\)')


def attrs_of(text):
    out = {}
    for m in ATTR.finditer(text):
        out[m.group(1)] = m.group(2) if m.group(2) is not None else m.group(3)
    return out


def res_to_abs(root, res_path):
    p = res_path.split("::", 1)[0]
    if not p.startswith("res://"):
        return None
    return os.path.join(root, p[len("res://"):].replace("/", os.sep))


def abs_to_res(root, abs_path):
    return "res://" + os.path.relpath(abs_path, root).replace(os.sep, "/")


def collect_uids(root, files):
    """Map uid -> list of res:// paths, from .uid sidecars, .import files and scene/resource headers."""
    uid_map = {}

    def add(uid, res):
        uid_map.setdefault(uid, [])
        if res not in uid_map[uid]:
            uid_map[uid].append(res)

    for full in files:
        try:
            if full.endswith(".uid"):
                with open(full, encoding="utf-8", errors="replace") as fh:
                    uid = fh.read().strip()
                if uid.startswith("uid://"):
                    add(uid, abs_to_res(root, full[:-4]))
            elif full.endswith(".import"):
                with open(full, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        m = re.match(r'^uid="(uid://[^"]+)"', line.strip())
                        if m:
                            add(m.group(1), abs_to_res(root, full[:-7]))
                            break
            elif full.endswith((".tscn", ".tres")):
                with open(full, encoding="utf-8", errors="replace") as fh:
                    first = fh.readline()
                m = HEADER_UID.match(first)
                if m:
                    add(m.group(1), abs_to_res(root, full))
        except OSError:
            continue
    return uid_map


def check_file(root, full, uid_map, by_basename, fix, problems):
    rel = abs_to_res(root, full)
    with open(full, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().split("\n")
    ext_ids, sub_ids = {}, {}
    nodes = set()
    instanced = set()
    root_seen = False
    changed = False

    def report(no, rule, msg):
        problems.append((rel, no, rule, msg))

    for idx, line in enumerate(lines):
        no = idx + 1
        m = EXT_RES.match(line)
        if m:
            a = attrs_of(m.group("attrs"))
            rid, path, uid = a.get("id"), a.get("path", ""), a.get("uid")
            if rid in ext_ids:
                report(no, "duplicate-id", 'ext_resource id "%s" already used on line %d' % (rid, ext_ids[rid]))
            ext_ids[rid] = no
            target = res_to_abs(root, path)
            exists = bool(target and os.path.exists(target))
            uid_paths = uid_map.get(uid, []) if uid else []
            if not exists:
                hint = ""
                live = [p for p in uid_paths if os.path.exists(res_to_abs(root, p) or "")]
                if live:
                    hint = " -> uid %s now lives at %s" % (uid, live[0])
                    if fix:
                        lines[idx] = line.replace('path="%s"' % path, 'path="%s"' % live[0])
                        changed = True
                        hint += " (fixed)"
                else:
                    cands = by_basename.get(os.path.basename(path.split("::", 1)[0]), [])
                    if cands:
                        hint = " -> same file name found at: " + ", ".join(cands[:3])
                report(no, "missing-path", "%s does not exist%s" % (path, hint))
            elif uid:
                if not uid_paths:
                    report(no, "unknown-uid", "%s not found in project; Godot will use the path %s" % (uid, path))
                elif path.split("::", 1)[0] not in uid_paths:
                    msg = "%s belongs to %s but path is %s (Godot loads the uid target)" % (
                        uid, ", ".join(uid_paths), path)
                    if fix:
                        lines[idx] = re.sub(r'\s+uid="%s"' % re.escape(uid), "", line)
                        changed = True
                        msg += " (stale uid removed; Godot rewrites it on next save)"
                    report(no, "uid-mismatch", msg)
            continue
        m = SUB_RES.match(line)
        if m:
            sid = m.group("id")
            if sid in sub_ids:
                report(no, "duplicate-id", 'sub_resource id "%s" already used on line %d' % (sid, sub_ids[sid]))
            sub_ids[sid] = no
            continue
        m = NODE.match(line)
        if m:
            a = attrs_of(m.group("attrs"))
            name, parent = a.get("name", ""), a.get("parent")
            for kind, rid in REF.findall(m.group("attrs")):
                if kind == "ExtResource" and rid not in ext_ids:
                    report(no, "undefined-id", 'ExtResource("%s") used before/without declaration' % rid)
            if parent is None:
                if root_seen:
                    report(no, "bad-parent", 'second root node "%s" (missing parent=)' % name)
                root_seen = True
                path = "."
            else:
                # An instanced root (inherited scene) has nodes that this file does not list.
                if parent != "." and parent not in nodes and "." not in instanced and not any(
                        parent == i or parent.startswith(i + "/") for i in instanced):
                    report(no, "bad-parent", 'node "%s" has parent "%s" which is not declared above' % (name, parent))
                path = name if parent == "." else parent + "/" + name
            nodes.add(path)
            if "instance" in a:
                instanced.add(path)
            continue
        m = CONN.match(line)
        if m:
            a = attrs_of(m.group("attrs"))
            for key in ("from", "to"):
                p = a.get(key)
                if p is None or p == "." or p in nodes:
                    continue
                if "." in instanced or any(p.startswith(i + "/") for i in instanced):
                    continue
                report(no, "bad-connection", 'connection %s="%s" (signal %s) names a node not in this scene'
                       % (key, p, a.get("signal", "?")))
            continue
        for kind, rid in REF.findall(line):
            table = ext_ids if kind == "ExtResource" else sub_ids
            if rid not in table:
                report(no, "undefined-id", '%s("%s") used before/without declaration' % (kind, rid))

    if changed:
        with open(full, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines))
        print("rewrote %s" % rel, file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Check Godot 4 .tscn/.tres files for missing paths, uid mismatches and dangling ids.",
        epilog="Example: python3 tscn_check.py ~/games/mygame   |   python3 tscn_check.py . --fix")
    ap.add_argument("project", help="folder containing project.godot")
    ap.add_argument("--fix", action="store_true",
                    help="repair missing paths from known uids and drop stale uids (edits files in place)")
    ap.add_argument("--quiet", action="store_true", help="print only the summary line")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.project)
    if not os.path.isfile(os.path.join(root, "project.godot")):
        print("error: %s has no project.godot" % root, file=sys.stderr)
        return 2

    all_files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            all_files.append(os.path.join(dirpath, fn))

    uid_map = collect_uids(root, all_files)
    by_basename = {}
    for f in all_files:
        if not f.endswith((".uid", ".import")):
            by_basename.setdefault(os.path.basename(f), []).append(abs_to_res(root, f))

    problems = []
    for uid, paths in sorted(uid_map.items()):
        if len(paths) > 1:
            problems.append(("(project)", 0, "duplicate-uid",
                             "%s claimed by %s - copy-pasted file? re-save one so it gets a new uid"
                             % (uid, ", ".join(paths))))
    scanned = 0
    for f in all_files:
        if f.endswith((".tscn", ".tres")):
            scanned += 1
            check_file(root, f, uid_map, by_basename, args.fix, problems)

    if not args.quiet:
        for rel, no, rule, msg in problems:
            print("%s:%d: [%s] %s" % (rel, no, rule, msg))
    print("%d problem(s) in %d scene/resource file(s)" % (len(problems), scanned), file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
