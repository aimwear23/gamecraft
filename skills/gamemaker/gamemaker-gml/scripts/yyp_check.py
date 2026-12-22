#!/usr/bin/env python3
"""Check a GameMaker (2.3+ / 2024+) project for broken references after editing files outside the IDE.

Checks:
  - the .yyp and every resource .yy it lists parse (GameMaker's trailing commas are tolerated)
  - every listed resource file exists and its name matches the entry
  - duplicate resource names
  - every {"name": ..., "path": "....yy"} reference inside any .yy points to an existing resource
  - "parent" folder references exist in the .yyp Folders list
  - object events listed in eventList have their .gml file, and .gml files in object folders belong to an event
  - resource folders on disk that the .yyp does not list (orphans)

Usage:
  python3 yyp_check.py PATH/TO/Project.yyp [--json] [--strict]

Exit code: 0 = no errors (warnings allowed unless --strict), 1 = errors, 2 = cannot read the project.
"""
import argparse
import json
import os
import sys

RESOURCE_DIRS = ("objects", "scripts", "rooms", "sprites", "sounds", "sequences", "tilesets", "fonts", "paths",
                 "shaders", "timelines", "notes", "extensions", "animcurves", "particles")

EVENT_PREFIX = {0: "Create", 1: "Destroy", 2: "Alarm", 3: "Step", 4: "Collision", 5: "Keyboard", 6: "Mouse",
                7: "Other", 8: "Draw", 9: "KeyPress", 10: "KeyRelease", 11: "Trigger", 12: "CleanUp",
                13: "Gesture", 14: "PreCreate"}


def strip_trailing_commas(text):
    """Remove commas that directly precede } or ] (outside strings)."""
    out = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


def load_yy(path):
    with open(path, encoding="utf-8-sig") as fh:
        text = fh.read()
    return json.loads(strip_trailing_commas(text))


def iter_refs(node):
    """Yield (name, path) for every resource reference dict in a parsed .yy."""
    if isinstance(node, dict):
        name, path = node.get("name"), node.get("path")
        if isinstance(name, str) and isinstance(path, str) and path.endswith(".yy") and len(node) <= 3:
            yield name, path
        for v in node.values():
            yield from iter_refs(v)
    elif isinstance(node, list):
        for v in node:
            yield from iter_refs(v)


def event_filename(ev):
    etype = ev.get("eventType")
    enum = ev.get("eventNum", 0)
    prefix = EVENT_PREFIX.get(etype)
    if prefix is None:
        return None
    if etype == 4:
        other = ev.get("collisionObjectId") or {}
        oname = other.get("name") if isinstance(other, dict) else None
        return f"Collision_{oname}.gml" if oname else None
    return f"{prefix}_{enum}.gml"


def check(yyp_path):
    errors, warnings = [], []
    root = os.path.dirname(os.path.abspath(yyp_path))
    try:
        project = load_yy(yyp_path)
    except (OSError, ValueError) as exc:
        return None, [f"cannot parse project file: {exc}"], []

    folders = set()
    for f in project.get("Folders", []) or []:
        p = f.get("folderPath") or f.get("path")
        if p:
            folders.add(p)

    entries = project.get("resources", []) or []
    by_name, by_path = {}, {}
    for entry in entries:
        rid = entry.get("id", entry)
        name, path = rid.get("name"), rid.get("path")
        if not name or not path:
            errors.append(f"malformed resources entry: {entry}")
            continue
        if name in by_name:
            errors.append(f"duplicate resource name '{name}' ({by_name[name]} and {path})")
        by_name[name] = path
        by_path[path.replace("\\", "/")] = name

    parsed = {}
    for name, path in by_name.items():
        full = os.path.join(root, path)
        if not os.path.isfile(full):
            errors.append(f"{name}: listed file missing: {path}")
            continue
        try:
            data = load_yy(full)
        except ValueError as exc:
            errors.append(f"{name}: cannot parse {path}: {exc}")
            continue
        parsed[name] = (path, data)
        for key in ("%Name", "name"):
            yy_name = data.get(key)
            if yy_name is not None and yy_name != name:
                errors.append(f"{name}: \"{key}\" inside {path} is '{yy_name}'")
        if os.path.splitext(os.path.basename(path))[0] != name:
            warnings.append(f"{name}: file name does not match resource name ({path})")

    for name, (path, data) in parsed.items():
        parent = data.get("parent")
        if isinstance(parent, dict):
            ppath = parent.get("path", "")
            if ppath.startswith("folders/") and folders and ppath not in folders:
                warnings.append(f"{name}: parent folder '{ppath}' not in project Folders")
        for rname, rpath in iter_refs({k: v for k, v in data.items() if k != "parent"}):
            norm = rpath.replace("\\", "/")
            if norm.startswith("folders/"):
                continue
            if norm not in by_path:
                errors.append(f"{name}: references '{rname}' at {rpath}, which is not in the project")
            elif by_path[norm] != rname:
                errors.append(f"{name}: reference name '{rname}' does not match resource '{by_path[norm]}' at {rpath}")

        if path.replace("\\", "/").startswith("objects/") and isinstance(data.get("eventList"), list):
            obj_dir = os.path.join(root, os.path.dirname(path))
            on_disk = {f for f in os.listdir(obj_dir) if f.endswith(".gml")}
            expected = set()
            for ev in data["eventList"]:
                fn = event_filename(ev)
                if fn is None:
                    warnings.append(f"{name}: unrecognised event {ev.get('eventType')}/{ev.get('eventNum')}")
                    continue
                expected.add(fn)
                if fn not in on_disk:
                    if ev.get("isDnD"):
                        continue
                    if fn.startswith("Collision_") and any(f.startswith("Collision_") for f in on_disk):
                        warnings.append(f"{name}: collision event file {fn} not found (other Collision_ files exist)")
                    else:
                        errors.append(f"{name}: event listed but code file missing: {fn}")
            for f in sorted(on_disk - expected):
                warnings.append(f"{name}: {f} is not referenced by any event (GameMaker ignores it)")

    listed_dirs = {os.path.dirname(p.replace("\\", "/")) for p in by_path}
    for rdir in RESOURCE_DIRS:
        base = os.path.join(root, rdir)
        if not os.path.isdir(base):
            continue
        for sub in sorted(os.listdir(base)):
            if os.path.isdir(os.path.join(base, sub)) and f"{rdir}/{sub}" not in listed_dirs:
                warnings.append(f"orphan folder not listed in .yyp: {rdir}/{sub}")

    summary = {"project": project.get("%Name", project.get("name")), "resources": len(by_name),
               "ide_version": (project.get("MetaData") or {}).get("IDEVersion")}
    return summary, errors, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a GameMaker .yyp project for broken files and references.")
    ap.add_argument("yyp", help="path to the project's .yyp file")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors for the exit code")
    a = ap.parse_args(argv)

    if not os.path.isfile(a.yyp) or not a.yyp.endswith(".yyp"):
        print(f"error: not a .yyp file: {a.yyp}", file=sys.stderr)
        return 2
    summary, errors, warnings = check(a.yyp)
    if summary is None:
        print(f"error: {errors[0]}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"summary": summary, "errors": errors, "warnings": warnings}, indent=2))
    else:
        print(f"Project {summary['project']} (IDE {summary['ide_version']}), {summary['resources']} resources")
        for e in errors:
            print(f"ERROR   {e}")
        for w in warnings:
            print(f"WARNING {w}")
        print(f"{len(errors)} error(s), {len(warnings)} warning(s)")
    if errors or (a.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
