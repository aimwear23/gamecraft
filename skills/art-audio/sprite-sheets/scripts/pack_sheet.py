#!/usr/bin/env python3
"""Pack a folder of PNG frames into one atlas PNG plus a JSON file of frame rects.

Standard library only (Python 3.9+): PNGs are decoded with zlib and struct.

Supported input PNGs: non-interlaced, bit depth 8, colour type RGBA, RGB,
grey, grey+alpha or palette (palette also at bit depth 1/2/4, with tRNS
transparency). 16-bit and interlaced (Adam7) files are rejected with a clear
message: re-export them as 8-bit, non-interlaced PNG.

Layouts:
  grid   every frame gets a cell the size of the largest frame; frames are
         anchored top-left in their cell. Best for engines that slice by a
         fixed cell size (hframes/vframes, Unity "Grid By Cell Size").
  shelf  frames sorted by height and placed left to right in rows ("shelves").
         Tighter; needs the JSON rects to slice.

Spacing:
  --padding N   transparent gap between frames and around the atlas edge
  --extrude N   copy each frame's outer pixel row/column outward N times, so
                linear filtering or mipmaps sample the frame's own colour
                instead of a neighbour (stops edge bleeding)
  --trim        crop fully transparent borders; the JSON keeps the original
                size and offset so the sprite can be drawn in the right place

JSON output (rects exclude padding and extrusion):
  {"frames": [{"name": "walk_01", "x": 1, "y": 1, "w": 16, "h": 16,
               "source_w": 16, "source_h": 16, "offset_x": 0, "offset_y": 0}],
   "meta": {"image": "atlas.png", "width": 69, "height": 35, "layout": "grid",
            "padding": 1, "extrude": 0, "cell_w": 16, "cell_h": 16, "columns": 4}}
"""
import argparse
import json
import math
import os
import re
import struct
import sys
import zlib

PNG_SIG = b"\x89PNG\r\n\x1a\n"


class PngError(Exception):
    pass


# ---------------------------------------------------------------- decoding

def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter(raw, width_bytes, height, bpp, path):
    rows, prev, i = [], bytearray(width_bytes), 0
    for y in range(height):
        if i >= len(raw):
            raise PngError("%s: image data is truncated" % path)
        ftype = raw[i]
        line = bytearray(raw[i + 1:i + 1 + width_bytes])
        i += 1 + width_bytes
        if len(line) != width_bytes:
            raise PngError("%s: image data is truncated" % path)
        if ftype == 1:
            for x in range(bpp, width_bytes):
                line[x] = (line[x] + line[x - bpp]) & 0xFF
        elif ftype == 2:
            for x in range(width_bytes):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif ftype == 3:
            for x in range(width_bytes):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif ftype == 4:
            for x in range(width_bytes):
                left = line[x - bpp] if x >= bpp else 0
                upleft = prev[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + _paeth(left, prev[x], upleft)) & 0xFF
        elif ftype != 0:
            raise PngError("%s: bad filter type %d on row %d" % (path, ftype, y))
        rows.append(line)
        prev = line
    return rows


def read_png(path):
    """Return (width, height, rgba bytearray)."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != PNG_SIG:
        raise PngError("%s: not a PNG file" % path)
    pos, ihdr, plte, trns, idat = 8, None, None, None, []
    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", chunk)
        elif ctype == b"PLTE":
            plte = chunk
        elif ctype == b"tRNS":
            trns = chunk
        elif ctype == b"IDAT":
            idat.append(chunk)
        elif ctype == b"IEND":
            break
    if ihdr is None:
        raise PngError("%s: missing IHDR chunk" % path)
    w, h, depth, color, _comp, _filt, interlace = ihdr
    names = {0: "grey", 2: "RGB", 3: "palette", 4: "grey+alpha", 6: "RGBA"}
    if color not in names:
        raise PngError("%s: unknown colour type %d" % (path, color))
    if interlace:
        raise PngError("%s: interlaced (Adam7) PNG is not supported; "
                       "re-export without interlacing" % path)
    if depth == 16:
        raise PngError("%s: 16-bit %s PNG is not supported; re-export as 8-bit"
                       % (path, names[color]))
    if depth != 8 and not (color == 3 and depth in (1, 2, 4)):
        raise PngError("%s: bit depth %d %s PNG is not supported; re-export as "
                       "8-bit RGBA" % (path, depth, names[color]))
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
    try:
        raw = zlib.decompress(b"".join(idat))
    except zlib.error as e:
        raise PngError("%s: corrupt image data (%s)" % (path, e))
    width_bytes = (w * channels * depth + 7) // 8
    bpp = max(1, channels * depth // 8)
    rows = _unfilter(raw, width_bytes, h, bpp, path)

    out = bytearray(w * h * 4)
    o = 0
    if color == 3:
        if plte is None:
            raise PngError("%s: palette PNG without PLTE chunk" % path)
        alpha = trns or b""
        per_byte, mask = 8 // depth, (1 << depth) - 1
        for line in rows:
            for x in range(w):
                if depth == 8:
                    idx = line[x]
                else:
                    byte = line[x // per_byte]
                    shift = 8 - depth * (x % per_byte + 1)
                    idx = (byte >> shift) & mask
                if idx * 3 + 2 >= len(plte):
                    raise PngError("%s: palette index %d out of range" % (path, idx))
                out[o:o + 3] = plte[idx * 3:idx * 3 + 3]
                out[o + 3] = alpha[idx] if idx < len(alpha) else 255
                o += 4
        return w, h, out
    key = None
    if trns and color == 0 and len(trns) >= 2:
        key = (struct.unpack(">H", trns[:2])[0] & 0xFF,)
    if trns and color == 2 and len(trns) >= 6:
        key = tuple(v & 0xFF for v in struct.unpack(">HHH", trns[:6]))
    for line in rows:
        for x in range(w):
            px = line[x * channels:(x + 1) * channels]
            if color == 6:
                out[o:o + 4] = px
            elif color == 2:
                out[o:o + 3] = px
                out[o + 3] = 0 if key == tuple(px) else 255
            elif color == 4:
                out[o:o + 4] = bytes((px[0], px[0], px[0], px[1]))
            else:
                out[o:o + 4] = bytes((px[0], px[0], px[0], 0 if key == (px[0],) else 255))
            o += 4
    return w, h, out


# ---------------------------------------------------------------- encoding

def write_png(path, w, h, rgba):
    def chunk(tag, body):
        return (struct.pack(">I", len(body)) + tag + body +
                struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))
    stride = w * 4
    raw = b"".join(b"\x00" + bytes(rgba[y * stride:(y + 1) * stride]) for y in range(h))
    with open(path, "wb") as f:
        f.write(PNG_SIG)
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


# ---------------------------------------------------------------- frames

class Frame:
    def __init__(self, name, w, h, px):
        self.name, self.src_w, self.src_h = name, w, h
        self.ox = self.oy = 0
        self.w, self.h, self.px = w, h, px
        self.x = self.y = 0

    def trim(self):
        w, px = self.src_w, self.px
        xs = [i % w for i in range(self.src_w * self.src_h) if px[i * 4 + 3]]
        if not xs:  # fully transparent: keep a 1x1 cell
            self.w = self.h = 1
            self.px = bytearray(4)
            return
        ys = [i // w for i in range(self.src_w * self.src_h) if px[i * 4 + 3]]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        nw, nh = x1 - x0 + 1, y1 - y0 + 1
        out = bytearray(nw * nh * 4)
        for y in range(nh):
            s = ((y0 + y) * w + x0) * 4
            out[y * nw * 4:(y + 1) * nw * 4] = px[s:s + nw * 4]
        self.ox, self.oy, self.w, self.h, self.px = x0, y0, nw, nh, out


def natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def next_pow2(n):
    return 1 << max(0, (n - 1).bit_length())


# ---------------------------------------------------------------- layouts

def layout_grid(frames, pad, ext, columns):
    cw = max(f.w for f in frames)
    ch = max(f.h for f in frames)
    cols = columns or math.ceil(math.sqrt(len(frames)))
    rows = math.ceil(len(frames) / cols)
    step_x, step_y = cw + 2 * ext + pad, ch + 2 * ext + pad
    for i, f in enumerate(frames):
        f.x = pad + ext + (i % cols) * step_x
        f.y = pad + ext + (i // cols) * step_y
    return pad + cols * step_x, pad + rows * step_y, {"cell_w": cw, "cell_h": ch, "columns": cols}


def layout_shelf(frames, pad, ext, max_width):
    if not max_width:
        area = sum((f.w + 2 * ext + pad) * (f.h + 2 * ext + pad) for f in frames)
        widest = max(f.w for f in frames) + 2 * ext + 2 * pad
        max_width = max(widest, next_pow2(int(math.sqrt(area)) + 1))
    order = sorted(frames, key=lambda f: (-f.h, -f.w, natural_key(f.name)))
    x = y = pad
    shelf_h = used_w = 0
    for f in order:
        fw, fh = f.w + 2 * ext, f.h + 2 * ext
        if fw + 2 * pad > max_width:
            raise PngError("frame %s (%d px wide with extrusion) does not fit in "
                           "--max-width %d" % (f.name, fw, max_width))
        if x + fw + pad > max_width:
            x, y, shelf_h = pad, y + shelf_h + pad, 0
        f.x, f.y = x + ext, y + ext
        x += fw + pad
        shelf_h = max(shelf_h, fh)
        used_w = max(used_w, x)
    return used_w, y + shelf_h + pad, {}


# ---------------------------------------------------------------- compose

def blit(atlas, aw, f, ext):
    for y in range(-ext, f.h + ext):
        sy = min(max(y, 0), f.h - 1)
        row = f.px[sy * f.w * 4:(sy + 1) * f.w * 4]
        dst = ((f.y + y) * aw + f.x) * 4
        atlas[dst:dst + f.w * 4] = row
        if ext:
            left, right = row[0:4], row[-4:]
            for e in range(1, ext + 1):
                d = ((f.y + y) * aw + f.x - e) * 4
                atlas[d:d + 4] = left
                d = ((f.y + y) * aw + f.x + f.w - 1 + e) * 4
                atlas[d:d + 4] = right


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Pack PNG frames from a folder into an atlas PNG and a JSON of frame rects.",
        epilog="examples:\n"
               "  pack_sheet.py frames/ -o hero            # hero.png + hero.json, grid\n"
               "  pack_sheet.py frames/ -o hero --layout shelf --padding 2 --extrude 1 --trim\n"
               "  pack_sheet.py frames/ -o hero --columns 8 --pot",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="folder of .png frames (sorted by natural name order)")
    ap.add_argument("-o", "--out", required=True,
                    help="output path without extension; writes OUT.png and OUT.json")
    ap.add_argument("--layout", choices=["grid", "shelf"], default="grid")
    ap.add_argument("--padding", type=int, default=1, help="gap in px between frames and at edges (default 1)")
    ap.add_argument("--extrude", type=int, default=0, help="px of edge extrusion per frame (default 0)")
    ap.add_argument("--columns", type=int, help="grid: number of columns (default: square-ish)")
    ap.add_argument("--max-width", type=int, help="shelf: atlas width limit (default: auto power of two)")
    ap.add_argument("--trim", action="store_true", help="crop transparent borders, record offsets")
    ap.add_argument("--pot", action="store_true", help="round atlas size up to powers of two")
    args = ap.parse_args(argv)

    try:
        if args.padding < 0 or args.extrude < 0:
            raise PngError("--padding and --extrude must be >= 0")
        if args.columns is not None and args.columns < 1:
            raise PngError("--columns must be >= 1")
        if not os.path.isdir(args.folder):
            raise PngError("%s is not a folder" % args.folder)
        names = sorted((n for n in os.listdir(args.folder) if n.lower().endswith(".png")),
                       key=natural_key)
        if not names:
            raise PngError("no .png files in %s" % args.folder)
        frames = []
        for n in names:
            w, h, px = read_png(os.path.join(args.folder, n))
            fr = Frame(os.path.splitext(n)[0], w, h, px)
            if args.trim:
                fr.trim()
            frames.append(fr)
        if args.layout == "grid":
            aw, ah, extra = layout_grid(frames, args.padding, args.extrude, args.columns)
        else:
            aw, ah, extra = layout_shelf(frames, args.padding, args.extrude, args.max_width)
        if args.pot:
            aw, ah = next_pow2(aw), next_pow2(ah)
        atlas = bytearray(aw * ah * 4)
        for f in frames:
            blit(atlas, aw, f, args.extrude)
        out_png, out_json = args.out + ".png", args.out + ".json"
        os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
        write_png(out_png, aw, ah, atlas)
        meta = {"image": os.path.basename(out_png), "width": aw, "height": ah,
                "layout": args.layout, "padding": args.padding, "extrude": args.extrude}
        meta.update(extra)
        doc = {"frames": [{"name": f.name, "x": f.x, "y": f.y, "w": f.w, "h": f.h,
                           "source_w": f.src_w, "source_h": f.src_h,
                           "offset_x": f.ox, "offset_y": f.oy} for f in frames],
               "meta": meta}
        with open(out_json, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2)
            fh.write("\n")
        print("packed %d frames into %s (%dx%d) and %s" % (len(frames), out_png, aw, ah, out_json))
    except (PngError, OSError) as e:
        print("pack_sheet: error: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
