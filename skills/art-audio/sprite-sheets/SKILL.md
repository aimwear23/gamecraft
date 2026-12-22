---
name: sprite-sheets
description: Packs animation frames into texture atlases and slices them in the engine - grid vs packed layouts, padding and edge extrusion against texture bleeding, trim offsets, frame metadata JSON, atlas size limits, and loading rects in Godot, Unity, Unreal and canvas. Ships a stdlib-only packer (pack_sheet.py) that turns a folder of PNG frames into an atlas PNG and JSON. Use when the user says "make a sprite sheet", "pack sprites into an atlas", "texture atlas", "lines between tiles", "texture bleeding", "sprite edges show neighbour pixels", "slice sprite sheet", "load sprite sheet JSON" or "reduce draw calls with an atlas".
---

# Sprite sheets

An atlas puts many frames into one texture so the GPU can draw them in one batch, and a metadata file says where
each frame is. It works when frames are separated by enough padding (and extrusion, if the texture is ever filtered)
that sampling never reaches a neighbour, and when the engine reads the exact same rectangles the packer wrote.

## Check first

- **What the engine already does.** Unity's Sprite Atlas and Godot/Unreal importers can pack or slice for you;
  Aseprite and other art tools export sheets directly (see `pixel-art-pipeline`). Use `scripts/pack_sheet.py`
  when frames arrive as loose PNGs and no packer is set up.
- **Filtering and mipmaps.** Nearest filtering without mipmaps needs only a little padding; linear filtering or
  mipmaps need extrusion and more padding (step 2).
- **Texture size limits.** 4096x4096 is widely safe on desktop and modern mobile; 2048x2048 is the conservative
  choice for old mobile devices and low-end WebGL. Split into several atlases rather than exceeding the target's
  limit.
- **How animations are named.** Frame files like `walk_01.png`, `walk_02.png` map naturally to an animation
  `walk`. Agree on this before packing.
- **Python 3.9+** for the script (standard library only).

## Playbook

### 1. Grid or packed?

| Layout | Use when | Cost |
|---|---|---|
| Grid (every cell the size of the largest frame) | Engine slices by cell size (Godot `hframes`/`vframes`, Unity Grid By Cell Size, Paper2D grid extract); frames are similar in size | Wastes space when sizes differ |
| Packed / shelf (frames placed by size) | Many differently sized frames, UI icons, effects | Needs the JSON rects to slice |

Keep each atlas to things drawn together (one character, one level's tiles, one UI screen). An atlas that mixes
everything forces the whole texture into memory for one icon.

### 2. Padding and extrusion

Bleeding (thin lines of a neighbouring frame or transparent edge) appears when sampling reads outside a frame's
rectangle:

- linear (bilinear) filtering reads a 2x2 neighbourhood,
- mipmaps average larger blocks at smaller sizes,
- sprites drawn at fractional positions or scales land between texels.

| Setup | Padding | Extrude |
|---|---|---|
| Nearest filter, no mipmaps, integer positions (strict pixel art) | 1-2 px | 0 |
| Nearest filter, camera at fractional positions or zoom | 2 px | 1 px |
| Linear filter, no mipmaps | 2 px | 1-2 px |
| Linear filter with mipmaps | 4-8 px (each mip level halves the gap) | 2-4 px |

Starting values; increase if lines remain. **Extrusion** copies each frame's outer row/column of pixels outward,
so a sample that strays still reads the frame's own colour. It matters most for tiles, which must join seamlessly.
Padding alone leaves transparent gaps, which show as dark seams between tiles under filtering.

### 3. Pack with the shipped script

`scripts/pack_sheet.py` reads every `.png` in a folder (natural sort: `walk_2` before `walk_10`), packs them and
writes `OUT.png` plus `OUT.json`:

```
python3 scripts/pack_sheet.py art/hero_frames -o build/hero                       # grid, 1 px padding
python3 scripts/pack_sheet.py art/hero_frames -o build/hero --columns 8           # grid, 8 columns
python3 scripts/pack_sheet.py art/fx -o build/fx --layout shelf --padding 2 --extrude 1 --trim
python3 scripts/pack_sheet.py art/tiles -o build/tiles --padding 2 --extrude 2 --pot
python3 scripts/pack_sheet.py --help
```

| Option | Meaning |
|---|---|
| `--layout grid\|shelf` | grid cells of the largest frame size, or rows sorted by height |
| `--padding N` | transparent gap between frames and at the atlas edge (default 1) |
| `--extrude N` | repeat edge pixels N times around each frame (default 0) |
| `--columns N` | grid columns (default: roughly square) |
| `--max-width N` | shelf: atlas width limit (default: automatic power of two) |
| `--trim` | crop transparent borders; JSON keeps original size and offset |
| `--pot` | round atlas width and height up to powers of two |

Input: non-interlaced 8-bit PNG in RGBA, RGB, grey, grey+alpha or palette (palette also at 1/2/4 bits, with
transparency). 16-bit or interlaced files fail with a message naming the file; re-export them as 8-bit,
non-interlaced. The script exits non-zero on any error.

Output JSON (rectangles exclude padding and extrusion):

```json
{
  "frames": [
    { "name": "walk_01", "x": 1, "y": 1, "w": 16, "h": 16,
      "source_w": 16, "source_h": 16, "offset_x": 0, "offset_y": 0 }
  ],
  "meta": { "image": "hero.png", "width": 69, "height": 35, "layout": "grid",
            "padding": 1, "extrude": 0, "cell_w": 16, "cell_h": 16, "columns": 4 }
}
```

`x, y, w, h` is the rectangle in the atlas, origin top-left. `source_w/h` is the frame's original size, and
`offset_x/y` is where the trimmed rectangle sat inside it. Without `--trim`, offsets are 0 and source size equals
`w/h`. Grid output also records `cell_w`, `cell_h` and `columns`.

### 4. Name frames so animations fall out

- `anim_NN.png` -> animation `anim`, frame order by number. The loaders below split the name at the last `_`.
- Store per-animation speed or per-frame durations next to the atlas (a small `anims.json`, or the art tool's tags),
  not hard-coded in scripts.
- Keep a consistent pivot (for example bottom centre of the source frame). With trimming, the pivot is relative to
  the *source* size, so add the offset when drawing.

### 5. Load the rectangles in the engine

**Godot 4: JSON to `SpriteFrames`**

```gdscript
static func load_sheet(json_path: String, texture: Texture2D, fps := 10.0) -> SpriteFrames:
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(json_path))
	var frames := SpriteFrames.new()
	for f in data["frames"]:
		var anim := String(f["name"]).rsplit("_", true, 1)[0]
		if not frames.has_animation(anim):
			frames.add_animation(anim)
			frames.set_animation_speed(anim, fps)
		var region := AtlasTexture.new()
		region.atlas = texture
		region.region = Rect2(f["x"], f["y"], f["w"], f["h"])
		# margin restores the trimmed border so every frame keeps its source size
		region.margin = Rect2(f["offset_x"], f["offset_y"], f["source_w"] - f["w"], f["source_h"] - f["h"])
		frames.add_frame(anim, region)
	if frames.has_animation(&"default") and frames.get_frame_count(&"default") == 0:
		frames.remove_animation(&"default")
	return frames
```

Assign the result to an `AnimatedSprite2D.sprite_frames`. For an untrimmed grid, `Sprite2D` with `hframes` =
`columns`, `vframes` = rows and `frame` = index works too, **only if padding is 0** (hframes assumes touching
cells); use the JSON when there is padding. Save the `SpriteFrames` as a `.tres` in an editor tool script to avoid
building it at runtime. Load `godot-animation` for playback.

**Unity: JSON to sprites (runtime) or editor slicing**

```csharp
// Unity's Rect origin is bottom-left: flip y.
var r = new Rect(f.x, tex.height - f.y - f.h, f.w, f.h);
// Pivot is normalised in the rect, origin bottom-left. This puts it at the bottom centre of the
// SOURCE frame, so trimmed frames stay aligned (untrimmed: (0.5, 0)).
var pivot = new Vector2((f.source_w * 0.5f - f.offset_x) / f.w,
                        (f.offset_y + f.h - f.source_h) / (float)f.h);
Sprite s = Sprite.Create(tex, r, pivot, pixelsPerUnit, 0, SpriteMeshType.FullRect);
```

For editor workflows, set the texture to Sprite Mode Multiple and use Sprite Editor >
Slice > Grid By Cell Size with the same padding (Offset = padding + extrude, Padding = 2 x extrude + padding), or
write an editor importer with the 2D Sprite package's data provider API. If the project already uses Sprite Atlas
(V2), let it pack and skip this script.

**Unreal 5 (Paper2D)**

Grid slicing (here and in Unity's editor) assumes every frame fills its cell: pack with the grid layout and no
`--trim`, from frames that share one canvas size. Import the atlas texture, apply Paper2D texture settings, then
right-click > Sprite Actions > Extract Sprites with
Grid mode, cell size = `cell_w` x `cell_h`, spacing = padding + 2 x extrude, margin = padding + extrude. For packed
layouts, create sprites with Source UV / Source Dimension set from the JSON in an editor utility. Build a Flipbook
from the sprites.

**Web canvas**

```ts
type Frame = { name: string; x: number; y: number; w: number; h: number;
               source_w: number; source_h: number; offset_x: number; offset_y: number };

function drawFrame(ctx: CanvasRenderingContext2D, atlas: HTMLImageElement, f: Frame,
                   px: number, py: number) {     // px,py: where the frame's source top-left goes
  ctx.drawImage(atlas, f.x, f.y, f.w, f.h,
                Math.round(px + f.offset_x), Math.round(py + f.offset_y), f.w, f.h);
}
// Group frames: const anims = Map<string, Frame[]> keyed by name.slice(0, name.lastIndexOf("_"))
```

### 6. Size and format rules

- Power-of-two sizes (`--pot`) are needed for mipmaps on WebGL 1 and for some GPU compression formats; otherwise
  they are optional.
- Do not lossy-compress pixel art atlases; for painted art, GPU compression (ASTC, BC7, ETC2) is fine once padding is
  large enough for its block size (4x4 blocks: keep 4 px padding).
- Premultiplied alpha: if the engine expects it, convert once at import; mixing modes causes dark or bright halos.
- Re-pack automatically in the build or a script whenever frames change; never hand-edit atlas PNGs.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Thin lines of neighbouring frames | Filtering or fractional positions with no padding | Padding 2 px + extrude 1 px; snap positions |
| Dark seams between tiles | Transparent padding sampled under filtering | Extrude tiles by 1-2 px |
| Seams only when zoomed out | Mipmaps averaging across frames | More padding, or disable mipmaps for sprites |
| Frames upside down or wrong in Unity | Top-left JSON vs bottom-left Unity rects | Flip y: `tex.height - y - h` |
| Character jumps around between frames | Trimmed frames drawn without offsets | Draw with `offset_x/y` or restore margins |
| Godot `hframes` slicing drifts | Atlas has padding | Load rects from JSON instead |
| `walk_10` plays before `walk_2` | Plain string sort | Natural sort (the script does this) |
| Script rejects a PNG | 16-bit or interlaced export | Re-export as 8-bit, non-interlaced PNG |
| Atlas fails to load on old phones | Larger than device texture limit | Keep to 2048 or split into several atlases |

## Done when

- [ ] Atlas PNG and JSON regenerate from source frames with one command.
- [ ] Padding/extrusion match the filtering mode, and no bleeding shows at 1x, at fractional camera positions and at
      the zoom levels the game uses.
- [ ] Every frame drawn in the engine lines up with its source pixel for pixel (compare a frame side by side).
- [ ] Trimmed frames keep a stable pivot across an animation.
- [ ] Atlas dimensions are within the weakest target device's texture limit.
- [ ] Draw calls dropped as expected after switching to the atlas (see `performance-budgets`).
