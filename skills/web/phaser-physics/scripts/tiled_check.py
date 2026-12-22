#!/usr/bin/env python3
"""Check a Tiled JSON map (.tmj / .json) for problems that break Phaser's tilemap loader,
and print the matching Phaser code (addTilesetImage / createLayer / object layers).

Standard library only. Never touches the network.

Exit codes: 0 = no errors (warnings allowed), 1 = errors found, 2 = could not read the file.
"""
import argparse
import json
import os
import sys


def walk_layers(layers, prefix=""):
    """Yield (phaser_name, layer) for every layer, flattening groups the way Phaser does ('Group/Layer')."""
    for layer in layers or []:
        if layer.get("type") == "group":
            yield from walk_layers(layer.get("layers"), prefix + layer.get("name", "") + "/")
        else:
            yield prefix + layer.get("name", ""), layer


def has_property(props, name):
    return any(p.get("name") == name for p in (props or []))


def check(path, check_images=True):
    errors, warnings, info = [], [], []
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if data.get("type") != "map":
        errors.append("Top-level 'type' is not 'map'. Export the map (File > Export As > JSON), not a tileset.")

    orientation = data.get("orientation", "orthogonal")
    if orientation not in ("orthogonal", "isometric", "staggered", "hexagonal"):
        errors.append(f"Unknown orientation '{orientation}'.")
    elif orientation != "orthogonal":
        warnings.append(f"Orientation is '{orientation}'. Phaser supports it, but Arcade Physics tile collision "
                        "is only reliable on orthogonal maps.")

    if data.get("infinite"):
        warnings.append("Map is infinite (chunked). Phaser loads it, but the map size becomes the chunk bounds; "
                        "set camera/world bounds from map.widthInPixels after loading, or disable "
                        "'Infinite' in Map Properties for a fixed-size level.")

    tw, th = data.get("tilewidth"), data.get("tileheight")
    info.append(f"Map {data.get('width')}x{data.get('height')} tiles of {tw}x{th} px, orientation {orientation}")

    map_dir = os.path.dirname(os.path.abspath(path))
    tileset_names = []
    collide_prop_found = False
    for ts in data.get("tilesets", []):
        if "source" in ts:
            errors.append(f"Tileset '{ts['source']}' is external. Phaser cannot read external tilesets: in Tiled "
                          "open the map, select the tileset, click 'Embed Tileset', then re-export.")
            continue
        name = ts.get("name", "?")
        if "image" not in ts:
            warnings.append(f"Tileset '{name}' is an image collection (one image per tile). Phaser cannot use it "
                            "with addTilesetImage for tile layers; use it only for tile objects, or make a "
                            "single-image tileset.")
            continue
        tileset_names.append(name)
        margin, spacing = ts.get("margin", 0), ts.get("spacing", 0)
        iw, ih = ts.get("imagewidth"), ts.get("imageheight")
        stw, sth = ts.get("tilewidth"), ts.get("tileheight")
        if iw and stw and (iw - 2 * margin + spacing) % (stw + spacing) != 0:
            warnings.append(f"Tileset '{name}': image width {iw} does not divide evenly into {stw}px tiles with "
                            f"margin {margin} and spacing {spacing}. Check the values or the last column is lost.")
        if ih and sth and (ih - 2 * margin + spacing) % (sth + spacing) != 0:
            warnings.append(f"Tileset '{name}': image height {ih} does not divide evenly into {sth}px tiles.")
        if margin == 0 and spacing == 0:
            info.append(f"Tileset '{name}' has no margin/spacing. If you see thin seams between tiles, extrude "
                        "the tileset (1px) and set margin=1, spacing=2.")
        if check_images:
            img_path = os.path.normpath(os.path.join(map_dir, ts["image"]))
            if not os.path.exists(img_path):
                warnings.append(f"Tileset '{name}' image not found at {img_path} (path is relative to the map file).")
        for tile in ts.get("tiles", []) or []:
            if has_property(tile.get("properties"), "collides"):
                collide_prop_found = True

    tile_layers, object_layers = [], []
    for pname, layer in walk_layers(data.get("layers")):
        ltype = layer.get("type")
        if ltype == "tilelayer":
            tile_layers.append(pname)
            if layer.get("compression"):
                errors.append(f"Layer '{pname}' uses '{layer['compression']}' compression, which Phaser skips. "
                              "Set Map Properties > Tile Layer Format to 'CSV' or 'Base64 (uncompressed)'.")
            if has_property(layer.get("properties"), "collides"):
                collide_prop_found = True
        elif ltype == "objectgroup":
            object_layers.append((pname, len(layer.get("objects", []))))
        elif ltype == "imagelayer":
            info.append(f"Image layer '{pname}' (read it with map.images, not createLayer).")

    if not tile_layers:
        warnings.append("No tile layers found.")
    if tile_layers and not collide_prop_found:
        info.append("No 'collides' property found on tiles or layers. Add a bool custom property "
                    "'collides' to solid tiles in the tileset to use setCollisionByProperty.")

    return data, errors, warnings, info, tileset_names, tile_layers, object_layers, collide_prop_found


def snippet(map_key, tileset_names, tile_layers, object_layers, collide):
    lines = [f"const map = this.make.tilemap({{ key: '{map_key}' }});"]
    for i, name in enumerate(tileset_names):
        lines.append(f"const ts{i} = map.addTilesetImage('{name}', '{name}'); "
                     f"// 2nd arg = texture key you loaded")
    all_ts = "[" + ", ".join(f"ts{i}" for i in range(len(tileset_names))) + "]"
    for name in tile_layers:
        var = "".join(c if c.isalnum() else "_" for c in name)
        lines.append(f"const {var} = map.createLayer('{name}', {all_ts}, 0, 0);")
        if collide:
            lines.append(f"{var}.setCollisionByProperty({{ collides: true }});")
    for name, count in object_layers:
        lines.append(f"const objs_{''.join(c if c.isalnum() else '_' for c in name)} = "
                     f"map.getObjectLayer('{name}').objects; // {count} objects")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Check a Tiled JSON map for Phaser compatibility (external tilesets, compressed layers, "
                    "bad margins, missing images) and print the Phaser loading code.")
    ap.add_argument("map", help="path to the exported Tiled map (.tmj or .json)")
    ap.add_argument("--key", default=None, help="tilemap key used in this.load.tilemapTiledJSON (default: file name)")
    ap.add_argument("--no-images", action="store_true", help="do not check that tileset image files exist")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)

    try:
        (_, errors, warnings, info, ts_names, tile_layers,
         object_layers, collide) = check(args.map, check_images=not args.no_images)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {args.map}: {exc}", file=sys.stderr)
        return 2

    key = args.key or os.path.splitext(os.path.basename(args.map))[0]
    code = snippet(key, ts_names, tile_layers, object_layers, collide)
    if args.json:
        print(json.dumps({"errors": errors, "warnings": warnings, "info": info, "tilesets": ts_names,
                          "tileLayers": tile_layers,
                          "objectLayers": [{"name": n, "objects": c} for n, c in object_layers],
                          "phaser": code}, indent=2))
    else:
        for msg in errors:
            print(f"ERROR   {msg}")
        for msg in warnings:
            print(f"WARN    {msg}")
        for msg in info:
            print(f"INFO    {msg}")
        print("\n// Phaser code for this map:")
        print(code)
        print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
