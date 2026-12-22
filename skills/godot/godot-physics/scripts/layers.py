#!/usr/bin/env python3
"""Inspect and edit Godot 4 physics layer names in project.godot, and convert names <-> bitmasks.

Examples:
  layers.py project.godot                       # table of named 2D and 3D physics layers
  layers.py project.godot --dim 3d              # only 3D
  layers.py project.godot --mask player enemy   # bitmask integer for those layer names (2D by default)
  layers.py project.godot --decode 13           # which layers bitmask 13 contains
  layers.py project.godot --gd                  # GDScript constants for the named layers
  layers.py project.godot --define 1=world 2=player 3=enemy   # write names (backs nothing up: use git)

Exit codes: 0 ok, 1 unknown layer name / bad value, 2 usage or file error. Standard library only.
"""
import argparse
import re
import sys

KEY = re.compile(r'^(2d|3d)_(physics|render|navigation)/layer_(\d+)\s*=\s*"((?:[^"\\]|\\.)*)"\s*$')
MAX_LAYER = {"physics": 32, "render": 20, "navigation": 32}


def read_names(lines):
    names = {}
    section = None
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s[1:-1]
            continue
        if section != "layer_names":
            continue
        m = KEY.match(s)
        if m:
            names[(m.group(1), m.group(2), int(m.group(3)))] = m.group(4)
    return names


def ident(name):
    out = re.sub(r"[^0-9A-Za-z]+", "_", name).strip("_").upper()
    return out if out and not out[0].isdigit() else "L_" + out


def write_names(path, lines, dim, kind, defs):
    """Insert or replace layer_names entries, keeping the rest of the file untouched."""
    start = end = None
    for i, line in enumerate(lines):
        s = line.strip()
        if s == "[layer_names]":
            start = i
            continue
        if start is not None and end is None and s.startswith("[") and s.endswith("]"):
            end = i
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append("[layer_names]")
        lines.append("")
        start, end = len(lines) - 2, len(lines)
    if end is None:
        end = len(lines)
    body = lines[start + 1:end]
    for num, name in defs:
        key = "%s_%s/layer_%d" % (dim, kind, num)
        entry = '%s="%s"' % (key, name.replace("\\", "\\\\").replace('"', '\\"'))
        for j, line in enumerate(body):
            if line.strip().startswith(key + "="):
                body[j] = entry
                break
        else:
            # keep a blank line before the next section
            insert_at = len(body)
            while insert_at > 0 and not body[insert_at - 1].strip():
                insert_at -= 1
            if insert_at == 0 and body and not body[0].strip():
                insert_at = 1          # keep the blank line right after the section header
            body.insert(insert_at, entry)
    if not body or body[-1].strip():
        body.append("")
    lines[start + 1:end] = body
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines).rstrip("\n") + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Godot 4 layer names <-> bitmask helper for project.godot.",
                                 epilog=__doc__.split("Examples:", 1)[1].split("Exit codes")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project_file", help="path to project.godot")
    ap.add_argument("--dim", choices=["2d", "3d"], default=None, help="2d or 3d (default: both for the table, 2d otherwise)")
    ap.add_argument("--kind", choices=["physics", "render", "navigation"], default="physics")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--mask", nargs="+", metavar="NAME_OR_NUMBER", help="print the bitmask for these layers")
    g.add_argument("--decode", type=int, metavar="INT", help="list the layers contained in a bitmask")
    g.add_argument("--gd", action="store_true", help="print a GDScript class with layer constants")
    g.add_argument("--define", nargs="+", metavar="N=NAME", help="write layer names into project.godot")
    args = ap.parse_args(argv)

    try:
        with open(args.project_file, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    if not any(l.strip().startswith("config_version") for l in lines):
        print("error: %s does not look like a project.godot" % args.project_file, file=sys.stderr)
        return 2

    names = read_names(lines)
    kind = args.kind
    max_layer = MAX_LAYER[kind]

    if args.define:
        dim = args.dim or "2d"
        defs = []
        for item in args.define:
            if "=" not in item:
                print("error: expected N=NAME, got %r" % item, file=sys.stderr)
                return 1
            num_s, name = item.split("=", 1)
            if not num_s.isdigit() or not 1 <= int(num_s) <= max_layer or not name:
                print("error: layer number must be 1-%d and name non-empty: %r" % (max_layer, item), file=sys.stderr)
                return 1
            defs.append((int(num_s), name))
        write_names(args.project_file, lines, dim, kind, defs)
        print("wrote %d %s %s layer name(s) to %s" % (len(defs), dim, kind, args.project_file))
        return 0

    dims = [args.dim] if args.dim else (["2d", "3d"] if not (args.mask or args.decode is not None or args.gd) else ["2d"])

    if args.mask:
        dim = dims[0]
        by_name = {v.lower(): k[2] for k, v in names.items() if k[0] == dim and k[1] == kind}
        value = 0
        for token in args.mask:
            if token.isdigit() and 1 <= int(token) <= max_layer:
                num = int(token)
            elif token.lower() in by_name:
                num = by_name[token.lower()]
            else:
                known = ", ".join(sorted(by_name)) or "(none named)"
                print("error: unknown %s %s layer %r; known: %s" % (dim, kind, token, known), file=sys.stderr)
                return 1
            value |= 1 << (num - 1)
        print(value)
        return 0

    if args.decode is not None:
        dim = dims[0]
        if args.decode < 0:
            print("error: bitmask must be >= 0", file=sys.stderr)
            return 1
        for num in range(1, 33):
            if args.decode & (1 << (num - 1)):
                print("layer %2d  bit %-11d %s" % (num, 1 << (num - 1), names.get((dim, kind, num), "(unnamed)")))
        return 0

    if args.gd:
        dim = dims[0]
        entries = sorted((k[2], v) for k, v in names.items() if k[0] == dim and k[1] == kind)
        print("class_name %sLayers" % ("Phys" if kind == "physics" else kind.capitalize()))
        print("extends RefCounted")
        print("## Generated from project.godot [layer_names] %s_%s. Layer numbers are 1-based in the editor." % (dim, kind))
        print("")
        for num, name in entries:
            print("const %s: int = %d        # layer %d bit value" % (ident(name), 1 << (num - 1), num))
        print("")
        for num, name in entries:
            print("const %s_NUMBER: int = %d   # for set_collision_layer_value()" % (ident(name), num))
        return 0

    for dim in dims:
        entries = sorted((k[2], v) for k, v in names.items() if k[0] == dim and k[1] == kind)
        print("%s %s layers" % (dim.upper(), kind))
        print("| Layer | Bit value | Name |")
        print("|---|---|---|")
        if not entries:
            print("| - | - | (no names set) |")
        for num, name in entries:
            print("| %d | %d | %s |" % (num, 1 << (num - 1), name))
        print("")
    return 0


if __name__ == "__main__":
    sys.exit(main())
