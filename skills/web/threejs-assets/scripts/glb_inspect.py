#!/usr/bin/env python3
"""Inspect a glTF 2.0 model (.glb or .gltf) before loading it in three.js.

Reports: file size, triangle and vertex counts, meshes, materials, textures with pixel sizes and estimated GPU
memory, animations, skins, and which three.js decoders the file needs (DRACOLoader, MeshoptDecoder, KTX2Loader).
Optionally fails when the model exceeds a size budget.

Standard library only. Never touches the network.
Exit codes: 0 = ok, 1 = over budget, 2 = unreadable or invalid file.
"""
import argparse
import json
import os
import struct
import sys

DECODERS = {
    "KHR_draco_mesh_compression": "DRACOLoader (gltfLoader.setDRACOLoader)",
    "EXT_meshopt_compression": "MeshoptDecoder (gltfLoader.setMeshoptDecoder)",
    "KHR_meshopt_compression": "MeshoptDecoder (gltfLoader.setMeshoptDecoder)",
    "KHR_texture_basisu": "KTX2Loader (gltfLoader.setKTX2Loader, needs detectSupport(renderer))",
}
BROWSER_NOTES = {
    "EXT_texture_webp": "WebP textures: fine in all current browsers.",
    "EXT_texture_avif": "AVIF textures: needs a browser with AVIF decode (Safari 16.4+, Chrome 85+, Firefox 93+).",
    "KHR_mesh_quantization": "Quantized attributes: supported by GLTFLoader natively, no decoder needed.",
}
COMPONENTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


class GltfError(Exception):
    pass


def read_gltf(path):
    """Return (json_dict, bin_bytes_or_None, base_dir)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    base = os.path.dirname(os.path.abspath(path))
    if raw[:4] == b"glTF":
        if len(raw) < 20:
            raise GltfError("GLB too short")
        _, version, length = struct.unpack_from("<4sII", raw, 0)
        if version != 2:
            raise GltfError(f"GLB version {version}; only glTF 2.0 is supported by three.js")
        offset, doc, binchunk = 12, None, None
        while offset + 8 <= min(length, len(raw)):
            clen, ctype = struct.unpack_from("<I4s", raw, offset)
            data = raw[offset + 8: offset + 8 + clen]
            if ctype == b"JSON":
                doc = json.loads(data.decode("utf-8"))
            elif ctype == b"BIN\x00":
                binchunk = data
            offset += 8 + clen
        if doc is None:
            raise GltfError("GLB has no JSON chunk")
        return doc, binchunk, base
    try:
        return json.loads(raw.decode("utf-8")), None, base
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GltfError(f"not a GLB and not valid glTF JSON: {exc}")


def image_size(data):
    """Return (width, height, kind) from image bytes, or (None, None, kind)."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return w, h, "png"
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seglen = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h, "jpeg"
            i += 2 + seglen
        return None, None, "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X" and len(data) >= 30:
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return w, h, "webp"
        if chunk == b"VP8 " and len(data) >= 30:
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF, "webp"
        if chunk == b"VP8L" and len(data) >= 25:
            b = data[21:25]
            w = 1 + (((b[1] & 0x3F) << 8) | b[0])
            h = 1 + (((b[3] & 0x0F) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
            return w, h, "webp"
        return None, None, "webp"
    if data[:12] == b"\xabKTX 20\xbb\r\n\x1a\n" and len(data) >= 28:
        w, h = struct.unpack_from("<II", data, 20)
        return w, h, "ktx2"
    return None, None, "unknown"


def buffer_bytes(doc, binchunk, base, index):
    buf = doc.get("buffers", [])[index]
    uri = buf.get("uri")
    if uri is None:
        return binchunk
    if uri.startswith("data:"):
        import base64
        return base64.b64decode(uri.split(",", 1)[1])
    p = os.path.join(base, uri)
    if os.path.exists(p):
        with open(p, "rb") as fh:
            return fh.read()
    return None


def image_bytes(doc, binchunk, base, img):
    if "bufferView" in img:
        bv = doc["bufferViews"][img["bufferView"]]
        data = buffer_bytes(doc, binchunk, base, bv["buffer"])
        if data is None:
            return None
        start = bv.get("byteOffset", 0)
        return data[start:start + bv["byteLength"]]
    uri = img.get("uri", "")
    if uri.startswith("data:"):
        import base64
        return base64.b64decode(uri.split(",", 1)[1])
    p = os.path.join(base, uri)
    if uri and os.path.exists(p):
        with open(p, "rb") as fh:
            return fh.read()
    return None


def analyse(path):
    doc, binchunk, base = read_gltf(path)
    accessors = doc.get("accessors", [])
    used = doc.get("extensionsUsed", [])
    required = doc.get("extensionsRequired", [])

    tris = verts = prims = 0
    for mesh in doc.get("meshes", []):
        for p in mesh.get("primitives", []):
            prims += 1
            mode = p.get("mode", 4)
            pos = p.get("attributes", {}).get("POSITION")
            vcount = accessors[pos]["count"] if pos is not None and pos < len(accessors) else 0
            verts += vcount
            icount = accessors[p["indices"]]["count"] if "indices" in p and p["indices"] < len(accessors) else vcount
            if mode == 4:
                tris += icount // 3
            elif mode in (5, 6):
                tris += max(0, icount - 2)

    # count instances: meshes referenced by several nodes are drawn several times
    mesh_refs = {}
    for node in doc.get("nodes", []):
        if "mesh" in node:
            mesh_refs[node["mesh"]] = mesh_refs.get(node["mesh"], 0) + 1

    textures = []
    gpu_bytes = 0
    for i, img in enumerate(doc.get("images", [])):
        data = image_bytes(doc, binchunk, base, img)
        w, h, kind = image_size(data) if data else (None, None, "missing")
        if w and h:
            bpp = 1.0 if kind == "ktx2" else 4.0          # KTX2 transcodes to ~1 byte/px (BC7/ASTC 4x4)
            est = int(w * h * bpp * 4 / 3)                # + mipmaps
            gpu_bytes += est
        else:
            est = None
        pot = bool(w and h and (w & (w - 1)) == 0 and (h & (h - 1)) == 0)
        textures.append({"index": i, "name": img.get("name") or img.get("uri") or f"image{i}",
                         "mime": img.get("mimeType", kind), "width": w, "height": h,
                         "fileBytes": len(data) if data else None, "gpuBytesEstimate": est,
                         "powerOfTwo": pot})

    anims = doc.get("animations", [])
    return {
        "file": path,
        "fileBytes": os.path.getsize(path),
        "generator": doc.get("asset", {}).get("generator"),
        "version": doc.get("asset", {}).get("version"),
        "meshes": len(doc.get("meshes", [])),
        "primitives": prims,
        "drawCallsEstimate": sum(len(doc["meshes"][m].get("primitives", [])) * n for m, n in mesh_refs.items()),
        "triangles": tris,
        "vertices": verts,
        "materials": len(doc.get("materials", [])),
        "textures": textures,
        "textureGpuBytesEstimate": gpu_bytes,
        "animations": [{"name": a.get("name", f"anim{i}"), "channels": len(a.get("channels", []))}
                       for i, a in enumerate(anims)],
        "skins": len(doc.get("skins", [])),
        "nodes": len(doc.get("nodes", [])),
        "extensionsUsed": used,
        "extensionsRequired": required,
        "decodersNeeded": sorted({DECODERS[e] for e in used if e in DECODERS}),
        "notes": [BROWSER_NOTES[e] for e in used if e in BROWSER_NOTES],
    }


def mb(n):
    return f"{n / 1048576:.2f} MB"


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Inspect a .glb/.gltf for three.js: triangles, textures, GPU memory estimate, animations and "
                    "required decoders. Optional budget flags make it exit 1 when exceeded.")
    ap.add_argument("model", help="path to .glb or .gltf")
    ap.add_argument("--max-mb", type=float, help="budget: maximum file size in MB")
    ap.add_argument("--max-tris", type=int, help="budget: maximum triangle count")
    ap.add_argument("--max-texture", type=int, help="budget: maximum texture width/height in pixels")
    ap.add_argument("--max-gpu-mb", type=float, help="budget: maximum estimated texture GPU memory in MB")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)

    try:
        r = analyse(args.model)
    except (OSError, GltfError, KeyError, IndexError, struct.error, ValueError) as exc:
        print(f"error: cannot inspect {args.model}: {exc}", file=sys.stderr)
        return 2

    over = []
    if args.max_mb is not None and r["fileBytes"] > args.max_mb * 1048576:
        over.append(f"file size {mb(r['fileBytes'])} > {args.max_mb} MB")
    if args.max_tris is not None and r["triangles"] > args.max_tris:
        over.append(f"triangles {r['triangles']} > {args.max_tris}")
    if args.max_texture is not None:
        for t in r["textures"]:
            if t["width"] and max(t["width"], t["height"]) > args.max_texture:
                over.append(f"texture '{t['name']}' {t['width']}x{t['height']} > {args.max_texture}px")
    if args.max_gpu_mb is not None and r["textureGpuBytesEstimate"] > args.max_gpu_mb * 1048576:
        over.append(f"texture GPU memory ~{mb(r['textureGpuBytesEstimate'])} > {args.max_gpu_mb} MB")
    r["overBudget"] = over

    if args.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"{r['file']}  ({mb(r['fileBytes'])}, glTF {r['version']}, generator: {r['generator']})")
        print(f"  meshes {r['meshes']}, primitives {r['primitives']}, ~draw calls {r['drawCallsEstimate']}, "
              f"materials {r['materials']}, nodes {r['nodes']}, skins {r['skins']}")
        print(f"  triangles {r['triangles']:,}, vertices {r['vertices']:,}")
        print(f"  textures {len(r['textures'])}, est. GPU memory {mb(r['textureGpuBytesEstimate'])}")
        for t in r["textures"]:
            size = f"{t['width']}x{t['height']}" if t["width"] else "size unknown"
            flag = "" if t["powerOfTwo"] or not t["width"] else "  (not power-of-two)"
            print(f"    - {t['name']}: {t['mime']} {size}{flag}")
        if r["animations"]:
            print("  animations: " + ", ".join(f"{a['name']} ({a['channels']} ch)" for a in r["animations"]))
        if r["extensionsUsed"]:
            print("  extensions used: " + ", ".join(r["extensionsUsed"]))
        for d in r["decodersNeeded"]:
            print(f"  NEEDS {d}")
        for n in r["notes"]:
            print(f"  note: {n}")
        for o in over:
            print(f"  OVER BUDGET: {o}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
