---
name: pixel-art-pipeline
description: Sets up a pixel art pipeline that stays crisp - choosing a base resolution that scales by whole numbers, a shared palette, nearest-neighbour filtering and integer scaling in Godot, Unity, Unreal and web, sprite size and animation timing conventions, Aseprite/LibreSprite export settings, and fixes for mixels and sub-pixel jitter. Use when the user says "pixel art looks blurry", "pixel art game resolution", "what resolution for pixel art", "pixels look uneven", "sprites shimmer when moving", "mixels", "pixel perfect", "export from Aseprite", "sprite size" or "how many frames for a walk cycle".
---

# Pixel art pipeline

Pixel art stays crisp only when every pixel of art maps to a whole square of screen pixels: one base resolution,
scaled by an integer, sampled with nearest-neighbour filtering, with positions snapped to the art grid. Decide the
base resolution and palette first, configure the engine once, and export art at 1x so the engine does the only
scaling.

## Check first

- **Art direction.** Is the game meant to look strictly pixel-perfect (every pixel same size, no rotation), or "hi-bit"
  with smooth rotation, zoom and high-resolution UI? The rules below are for strict; note any deliberate exception.
- **Existing assets.** Measure sprite and tile sizes in pixels. Mixed sizes and pre-upscaled exports are the usual
  source of trouble.
- **Engine and version.** Settings named here: Godot 4.2+ (integer scale mode arrived in 4.2), Unity 2022.3+/6 with
  URP 2D, Unreal 5.x with Paper2D, browsers with canvas 2D or WebGL. For older versions look up the equivalent
  setting; the principles do not change.
- **Target screens.** 1080p monitors, 1440p, 4K, Steam Deck (1280x800), phones. They decide the base resolution.

## Playbook

### 1. Pick a base resolution that divides common screens

| Base | 1280x720 | 1920x1080 | 2560x1440 | 3840x2160 | Notes |
|---|---|---|---|---|---|
| 320x180 | x4 | x6 | x8 | x12 | Very chunky; small sprites (16 px characters) |
| 384x216 | x3.33 | x5 | x6.67 | x10 | Not integer at 720p/1440p: borders there |
| 480x270 | x2.67 | x4 | x5.33 | x8 | Good middle ground for 1080p/4K |
| 640x360 | x2 | x3 | x4 | x6 | Detailed; 32 px characters |

- Pick a 16:9 base that is an integer factor of 1080p and 4K. With integer scaling, the leftover space becomes
  borders (letterbox) or extra visible world, a design choice to make early.
- Steam Deck 1280x800: 320x180 and 640x360 scale to 1280x720 with 40 px bars top and bottom.
- Showing a little extra world on wider screens instead of bars is fine if level design and the camera allow it.

### 2. Choose and share one palette

- Pick a fixed palette (16-32 colours is a common starting range) before drawing production art. Keep it as a
  `.gpl` or `.hex` file in the repo and load it in every art tool.
- Build ramps with hue shifting: shadows drift toward blue/purple, highlights toward yellow, rather than only
  darker/lighter versions of one hue.
- Reserve distinct, high-contrast colours for gameplay-critical things (player, hazards, pickups) and check them in
  greyscale (see `game-accessibility`).
- Palette swaps (team colours, damage flash) are easiest when sprites use exact palette colours: a shader maps
  each palette colour to another.

### 3. Configure the engine: nearest filtering + integer scaling + snapping

**Godot 4.2+**

- Project Settings > Rendering > Textures > Canvas Textures > Default Texture Filter = **Nearest**.
- Display > Window: Viewport Width/Height = base resolution (for example 480x270); Window Width/Height Override =
  a comfortable start size (1920x1080); Stretch Mode = **viewport**; Aspect = **keep**; Scale Mode = **integer**.
- Rendering > 2D > Snap: enable **Snap 2D Transforms to Pixel** and **Snap 2D Vertices to Pixel** for strict
  pixel art.
- Import: textures need no mipmaps for 2D; turn Fix Alpha Border on so edges do not get dark fringes if filtering is
  ever used.

**Unity (URP 2D)**

- Texture import for every sprite: Filter Mode **Point (no filter)**, Compression **None**, Generate Mip Maps
  **off**, the same **Pixels Per Unit** across the project (for example 16 when tiles are 16 px).
- Add the **Pixel Perfect Camera** component to the camera: Assets Pixels Per Unit = that PPU, Reference Resolution =
  base resolution, enable Crop Frame (X and Y) for bars, Grid Snapping = Upscale Render Texture for strict pixels
  or Pixel Snapping for crisp sprites with smoother camera motion. With Cinemachine, add the
  `CinemachinePixelPerfect` extension.
- Sprite Renderer: Draw Mode Simple; avoid scaling transforms by non-integers.

**Unreal 5 (Paper2D)**

- Right-click textures > Sprite Actions > **Apply Paper2D Texture Settings** (sets nearest-neighbour filtering,
  no mipmaps and a suitable compression for sprites).
- Project Settings > Paper2D: set Default Pixels Per Unreal Unit to match the art (for example 1).
- Use an orthographic camera whose Ortho Width = base width / pixels per unit, and render at the base resolution
  (screen percentage or a render target) then upscale by an integer if strict pixels are required.

**Web (canvas 2D)**

```ts
const BASE_W = 480, BASE_H = 270;
const canvas = document.querySelector("canvas")!;
canvas.width = BASE_W; canvas.height = BASE_H;                 // draw at base resolution
const ctx = canvas.getContext("2d")!;
ctx.imageSmoothingEnabled = false;                              // nearest when drawing sprites
canvas.style.imageRendering = "pixelated";                      // nearest when the browser scales the canvas

function fit() {
  const dpr = window.devicePixelRatio || 1;                     // scale in physical pixels, not CSS pixels
  const scale = Math.max(1, Math.floor(Math.min(innerWidth * dpr / BASE_W, innerHeight * dpr / BASE_H)));
  canvas.style.width = `${(BASE_W * scale) / dpr}px`;
  canvas.style.height = `${(BASE_H * scale) / dpr}px`;
}
addEventListener("resize", fit); fit();
```

Load `canvas-game-loop` for the loop itself, `godot-animation` for Godot sprite animation.

### 4. Sprite and tile size conventions

- One tile size for the whole game: 8, 16 or 32 px (16 is the most common). Characters relate to it: 16x16,
  16x24 or 16x32 on a 16 px grid; 32x32 to 32x48 on a 32 px grid.
- One pixel density everywhere: a "pixel" in the background, character, UI and effects is the same size on screen.
- Canvas size per animation stays constant (pad frames to the largest pose) with a consistent pivot point (feet
  centre for characters), so frames do not wobble when played.
- Leave at least 1 px of transparent margin inside each frame if sprites will be packed and filtered later.

### 5. Animation frame counts and timing

Starting values; the user's style decides the final counts.

| Animation | Frames | Timing |
|---|---|---|
| Idle (breathing) | 2-6 | 150-300 ms per frame, or hold the first frame longer |
| Walk | 4-8 | 80-120 ms per frame |
| Run | 6-8 | 60-100 ms per frame |
| Jump | 1-3 rise, 1 apex, 1-2 fall, 1-2 land | Driven by vertical speed, not a timer |
| Attack | 1-2 anticipation, 1 strike, 2-4 recovery | Strike frame shortest (40-60 ms); anticipation readable (80-150 ms) |
| Hit / hurt | 1-2 | Hold 100-200 ms with a flash (see `game-juice`) |
| Death | 4-10 | Last frame holds |

- Use per-frame durations (Aseprite stores them) instead of one fixed fps; holding key poses is what makes pixel
  animation read well.
- Gameplay events (damage, spawn projectile) fire from named frames, not from timers that drift from the art.
- Match walk cycle speed to movement speed so feet do not slide: distance travelled per cycle = stride length shown
  in the art.

### 6. Export from Aseprite or LibreSprite

Export at **1x**. Never export pre-scaled sprites; the engine scales.

Aseprite command line (also available through File > Export Sprite Sheet):

```
aseprite -b hero.aseprite --sheet hero.png --data hero.json --format json-array \
  --sheet-type packed --list-tags --shape-padding 2 --extrude
```

- `--list-tags` puts animation tags (idle, walk) into the JSON; `--format json-array` keeps frame order.
- `--shape-padding` puts space between frames; `--extrude` repeats edge pixels (useful if the engine filters or
  uses mipmaps; harmless otherwise).
- `--trim` saves space but frames then need offsets; only use it if the importer reads `spriteSourceSize`.
- `--split-layers` (placed before the input file) and `--filename-format` help export layers or tags separately.
- LibreSprite is based on an older Aseprite version and supports `--sheet` and `--data` but not every newer flag;
  check `libresprite --help` before scripting.
- Packing frames from separate PNGs instead: see `sprite-sheets` and its `pack_sheet.py`.

### 7. Avoid mixels

Mixels are pixels of different sizes on screen at once. Causes and fixes:

- **Non-integer scaling of sprites** (a 1.5x power-up, a zoom of 1.25): scale by whole numbers or draw a larger
  version.
- **Rotation**: rotating pixel art resamples it. Draw rotations as frames (8 or 16 directions), or accept smooth
  rotation as a deliberate "hi-bit" style.
- **Mixed source resolutions**: an asset pack drawn at a different density. Redraw or rescale the source by an
  integer and clean up by hand.
- **High-resolution UI or text**: decide deliberately. Either pixel fonts at the base resolution scaled with the
  game, or crisp high-resolution UI rendered on top of the upscaled game (cleaner text, still a consistent rule).
- **Camera zoom**: zoom only in integer steps, or render the world at base resolution and zoom the final image.

### 8. Stop sub-pixel jitter

Keep positions as floats for physics, but **render** on whole pixels, and use the same rounding rule for camera and
sprites:

```ts
// Movement keeps its fractional part, so slow speeds still move at the right average rate.
entity.x += entity.vx * dt;                         // float, in base-resolution pixels
const drawX = Math.round(entity.x - cam.x);         // round the difference, once, at draw time
const drawY = Math.round(entity.y - cam.y);
ctx.drawImage(sheet, fx, fy, fw, fh, drawX, drawY, fw, fh);
```

- Round the camera position the same way (see `camera-systems`, step 5); rounding sprite and camera with different
  rules makes the player shimmer by one pixel.
- Parallax layers move at fractional speeds by design: round each layer's offset separately.
- Diagonal movement at low speeds produces stair-stepping; normalising the direction and keeping the float position
  makes it even over time.
- Never round velocity or store rounded positions back into physics; slow objects would stop moving.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Sprites blurry | Linear filtering | Nearest/point filter project-wide and on imports |
| Some pixels wider than others | Non-integer final scale | Integer scale mode; accept bars or extra view |
| Dark or coloured fringes around sprites | Filtering or mipmaps sampling neighbours | Nearest filtering, no mipmaps; padding/extrusion in atlases |
| Player shimmers against the background | Camera and sprites rounded differently, or not at all | Snap both at draw time with one rule |
| Slow objects freeze | Positions rounded in physics | Keep float positions; round only for drawing |
| Art looks mushy after export | Exported at 2x or 4x and scaled again | Export at 1x |
| Character wobbles between frames | Inconsistent canvas size or pivot | Same canvas size and pivot for all frames |
| Feet slide while walking | Animation speed not tied to movement speed | Match cycle stride to velocity |
| Compression artefacts in colours | Lossy texture compression | No compression (or lossless) for pixel art |

## Done when

- [ ] Base resolution is chosen and documented, and scales by integers to 1080p and 4K.
- [ ] Every sprite renders with nearest filtering and no mipmaps; no compression artefacts.
- [ ] At 720p, 1080p, 1440p and 4K windows every art pixel is a uniform square (screenshot and zoom in to check).
- [ ] Moving the player and camera produces no shimmer or one-pixel wobble.
- [ ] All assets share one pixel density and one palette file lives in the repo.
- [ ] Animations use per-frame timings, frames share canvas size and pivot, and gameplay events fire from frames.
- [ ] Art is exported at 1x with a repeatable command or preset.
