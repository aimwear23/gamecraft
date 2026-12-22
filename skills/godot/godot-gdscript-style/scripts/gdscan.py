#!/usr/bin/env python3
"""Scan a Godot project for Godot 3 leftovers and (optionally) missing static types.

Reads .gd, .tscn, .tres and project.godot files. Prints one finding per line:
    path:line: [rule] message -> suggested Godot 4 form

Exit codes: 0 no findings, 1 findings, 2 usage error.
Standard library only; never touches the network.
"""
import argparse
import json
import os
import re
import sys

SKIP_DIRS = {".godot", ".import", ".git", "addons", "build", "export"}

# (rule id, regex, message). Applied to .gd lines with comments and strings stripped.
PORT_RULES = [
    ("export", re.compile(r"^\s*export\b(\s*\(|\s+var\b)"), "Godot 3 export -> @export var name: Type = value"),
    ("onready", re.compile(r"^\s*onready\s+var\b"), "onready var -> @onready var"),
    ("tool", re.compile(r"^\s*tool\s*$"), "tool -> @tool (first line)"),
    ("yield", re.compile(r"\byield\s*\("), "yield(obj, \"sig\") -> await obj.sig"),
    ("setget", re.compile(r"\bsetget\b"), "setget -> property set(value): / get: blocks"),
    ("connect-string", re.compile(r"\.?\bconnect\s*\(\s*\"[^\"]+\"\s*,\s*self\b"),
     "connect(\"sig\", self, \"m\") -> sig.connect(m)"),
    ("rpc-keyword", re.compile(r"^\s*(master|puppet|remote|remotesync|mastersync|puppetsync)\s+func\b"),
     "rpc keyword -> @rpc(...) annotation"),
    ("kinematic", re.compile(r"\bKinematicBody(2D)?\b"), "KinematicBody -> CharacterBody2D/3D"),
    ("spatial", re.compile(r"\bextends\s+Spatial\b"), "Spatial -> Node3D"),
    ("position-node", re.compile(r"\bPosition(2D|3D)\b"), "Position2D/3D -> Marker2D/3D"),
    ("move-and-slide-args", re.compile(r"\bmove_and_slide\s*\(\s*[^)\s]"),
     "move_and_slide(v, up) -> set velocity/up_direction, call move_and_slide()"),
    ("instance", re.compile(r"\.instance\s*\(\s*\)"), ".instance() -> .instantiate()"),
    ("empty", re.compile(r"\.empty\s*\(\s*\)"), ".empty() -> .is_empty()"),
    ("rand-range", re.compile(r"\brand_range\s*\("), "rand_range -> randf_range"),
    ("deg2rad", re.compile(r"\b(deg2rad|rad2deg)\s*\("), "deg2rad/rad2deg -> deg_to_rad/rad_to_deg"),
    ("str2var", re.compile(r"\b(str2var|var2str)\s*\("), "str2var/var2str -> str_to_var/var_to_str"),
    ("stepify", re.compile(r"\bstepify\s*\("), "stepify -> snapped"),
    ("linear-interpolate", re.compile(r"\.linear_interpolate\s*\("), "linear_interpolate -> lerp"),
    ("xform", re.compile(r"\.xform(_inv)?\s*\("), "xform(v) -> transform * v"),
    ("pool-array", re.compile(r"\bPool(String|Byte|Int|Real|Vector2|Vector3|Color)Array\b"),
     "PoolXArray -> PackedXArray"),
    ("os-ticks", re.compile(r"\bOS\.get_ticks_(msec|usec)\s*\("), "OS.get_ticks_* -> Time.get_ticks_*"),
    ("change-scene", re.compile(r"\.change_scene\s*\("), "change_scene -> change_scene_to_file"),
    ("file-class", re.compile(r"\b(File|Directory)\.new\s*\("), "File/Directory.new() -> FileAccess.open / DirAccess.open"),
    ("json-old", re.compile(r"\b(to_json|parse_json)\s*\("), "to_json/parse_json -> JSON.stringify / JSON.parse_string"),
    ("funcref", re.compile(r"\bfuncref\s*\("), "funcref -> Callable(obj, \"method\") or obj.method"),
    ("tween-node", re.compile(r"\binterpolate_property\s*\("), "Tween node -> create_tween().tween_property()"),
    ("rect-props", re.compile(r"\brect_(position|size|min_size|rotation|scale|pivot_offset|global_position)\b"),
     "rect_* -> position/size/custom_minimum_size/..."),
    ("theme-override", re.compile(r"\badd_(color|stylebox|font|constant|icon)_override\s*\("),
     "add_*_override -> add_theme_*_override"),
    ("button-const", re.compile(r"\bBUTTON_(LEFT|RIGHT|MIDDLE|WHEEL_UP|WHEEL_DOWN)\b"), "BUTTON_* -> MOUSE_BUTTON_*"),
    ("old-types", re.compile(r"\b(Quat|Transform)\s*\("), "Quat/Transform -> Quaternion/Transform3D"),
]

TSCN_RULES = [
    ("scene-format", re.compile(r"^\[gd_(scene|resource)\b.*\bformat=2\b"), "format=2 file: Godot 3 scene/resource"),
    ("scene-node-type", re.compile(r"type=\"(KinematicBody2D|KinematicBody|Spatial|Position2D|Position3D|YSort|"
                                   r"Navigation2D|Navigation|Particles2D|Particles|VisibilityNotifier2D)\""),
     "Godot 3 node type in scene"),
]

UNTYPED_VAR = re.compile(r"^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:static\s+)?var\s+(\w+)\s*(=|$)")
FUNC_DEF = re.compile(r"^\s*(?:static\s+)?func\s+(\w+)\s*\((.*)\)\s*(->\s*[\w\[\], ]+)?\s*:")
CONST_DEF = re.compile(r"^\s*const\s+\w+\s*=")


def strip_code(line):
    """Remove string literals and comments so rules do not fire inside them."""
    out = []
    i, n = 0, len(line)
    quote = None
    while i < n:
        c = line[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
                out.append('""')
            i += 1
            continue
        if c in ('"', "'"):
            quote = c
            i += 1
            continue
        if c == "#":
            break
        out.append(c)
        i += 1
    return "".join(out)


def split_params(params):
    depth, cur, parts = 0, [], []
    for c in params:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
    if "".join(cur).strip():
        parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def scan_gd(path, rel, check_types, findings):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            raw_lines = fh.read().splitlines()
    except OSError as exc:
        findings.append({"file": rel, "line": 0, "rule": "io", "message": str(exc)})
        return
    for no, raw in enumerate(raw_lines, 1):
        # export/connect rules need the string content, so check them on the comment-stripped line
        code = strip_code(raw)
        if not code.strip():
            continue
        for rule, rx, msg in PORT_RULES:
            target = raw.split("#", 1)[0] if rule == "connect-string" else code
            if rx.search(target):
                findings.append({"file": rel, "line": no, "rule": rule, "message": msg})
        if not check_types:
            continue
        m = UNTYPED_VAR.match(code)
        if m and not CONST_DEF.match(code):
            findings.append({"file": rel, "line": no, "rule": "untyped-var",
                             "message": "var %s has no type -> var %s: Type = ... (or := with a typed literal)"
                                        % (m.group(1), m.group(1))})
        f = FUNC_DEF.match(code)
        if f:
            name, params, ret = f.group(1), f.group(2), f.group(3)
            if not ret:
                findings.append({"file": rel, "line": no, "rule": "no-return-type",
                                 "message": "func %s has no return type -> add -> void / -> Type" % name})
            for p in split_params(params):
                pname = p.split("=")[0].strip()
                if pname.startswith("..."):
                    pname = pname[3:]
                if ":" not in pname:
                    findings.append({"file": rel, "line": no, "rule": "untyped-param",
                                     "message": "param '%s' of %s has no type" % (pname, name)})


def scan_text(path, rel, rules, findings):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for no, line in enumerate(fh, 1):
                for rule, rx, msg in rules:
                    if rx.search(line):
                        findings.append({"file": rel, "line": no, "rule": rule, "message": msg})
    except OSError as exc:
        findings.append({"file": rel, "line": 0, "rule": "io", "message": str(exc)})


def scan_project_file(path, rel, findings):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for no, line in enumerate(fh, 1):
                if re.match(r"^\s*config_version\s*=\s*4\s*$", line):
                    findings.append({"file": rel, "line": no, "rule": "project-version",
                                     "message": "config_version=4: this is a Godot 3 project; upgrade before editing"})
    except OSError as exc:
        findings.append({"file": rel, "line": 0, "rule": "io", "message": str(exc)})


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Find Godot 3 leftovers (and optionally missing static types) in a Godot project.",
        epilog="Example: python3 gdscan.py ~/games/mygame --types")
    ap.add_argument("path", help="project folder (containing project.godot) or a single .gd file")
    ap.add_argument("--types", action="store_true", help="also report untyped vars, params and missing return types")
    ap.add_argument("--include-addons", action="store_true", help="also scan res://addons (skipped by default)")
    ap.add_argument("--json", action="store_true", help="print findings as JSON")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.path)
    if not os.path.exists(root):
        print("error: %s does not exist" % root, file=sys.stderr)
        return 2
    skip = set(SKIP_DIRS)
    if args.include_addons:
        skip.discard("addons")

    findings = []
    files = []
    if os.path.isfile(root):
        files.append((root, os.path.basename(root)))
        base = os.path.dirname(root)
    else:
        base = root
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in skip)
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                files.append((full, os.path.relpath(full, base)))
    for full, rel in files:
        if full.endswith(".gd"):
            scan_gd(full, rel, args.types, findings)
        elif full.endswith((".tscn", ".tres")):
            scan_text(full, rel, TSCN_RULES, findings)
        elif os.path.basename(full) == "project.godot":
            scan_project_file(full, rel, findings)

    if args.json:
        print(json.dumps(findings, indent=2))
    else:
        for f in findings:
            print("%s:%d: [%s] %s" % (f["file"], f["line"], f["rule"], f["message"]))
        print("%d finding(s) in %d file(s) scanned" % (len(findings), len(files)), file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
