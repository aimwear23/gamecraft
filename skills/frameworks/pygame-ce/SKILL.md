---
name: pygame-ce
description: Build 2D games with pygame-ce 2.5 - main loop with Clock and delta time (or fixed step), sprites and groups, Rect/FRect collision with tiles, convert/convert_alpha, pixel-art scaling with SCALED, mixer sounds and music, input including just-pressed keys and controllers, and packaging with PyInstaller or pygbag for the web. Use when someone says "pygame game", "pygame-ce", "pygame is slow", "pygame sprite collision", "pygame delta time", "pygame fullscreen scaling", "pygame sound not playing", "pygame to exe", "pygbag", or "pygame in the browser".
---

# pygame-ce

pygame-ce (Community Edition) is the actively maintained fork of pygame and installs as the same `import pygame`.
Fast, correct pygame code rests on a few habits: convert every image once after the window exists, draw at a small
logical resolution and let `SCALED` enlarge it, move by `speed * dt` (or a fixed step), store positions as floats
(`FRect`/`Vector2`) and resolve collisions one axis at a time.

## Check first

- Which package is installed? Run `python -c "import pygame; print(pygame.version.ver, getattr(pygame, 'IS_CE', False))"`.
  `IS_CE` is `True` for pygame-ce (`pip show pygame-ce` confirms it too). Written for **pygame-ce 2.5.x** (Python 3.9+; recent 2.5 releases need newer
  Python, check PyPI). Features used here and the version that added them: `FRect` 2.2, `key.get_just_pressed()`
  2.4, `mouse.get_just_pressed()` 2.5, `pygame.Window` 2.4. On upstream `pygame` (not ce) replace `FRect` with `Rect` plus float `Vector2`
  positions and track just-pressed keys from `KEYDOWN` events.
- Never install both `pygame` and `pygame-ce` in one environment; they overwrite each other's files.
  Fix with `pip uninstall pygame pygame-ce -y && pip install pygame-ce`.
- Look for an existing loop structure (`while running:` in `main.py`, a `Game` class, scene/state classes) and
  extend it instead of restructuring.
- Target platform: desktop only, or also the web via pygbag? pygbag needs an `async` main loop (step 7) and `.ogg`
  audio; write the loop that way from the start if web is planned.
- Logical resolution and art style come from the user's assets. Starting value if none: 320x180 pixel art.

## Playbook

### 1. Window, scaling and the loop

```python
# main.py
import pygame

WIDTH, HEIGHT = 320, 180          # starting value: logical resolution
FPS = 60

pygame.mixer.pre_init(44100, -16, 2, 512)   # small buffer = low sound latency; call before init()
pygame.init()
try:
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED | pygame.RESIZABLE, vsync=1)
except pygame.error:                       # no vsync on this machine
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED | pygame.RESIZABLE)
pygame.display.set_caption("My Game")
clock = pygame.time.Clock()

def main():
    running = True
    while running:
        dt = min(clock.tick(FPS) / 1000, 0.05)   # seconds; clamp so a stall can't teleport objects
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                pygame.display.toggle_fullscreen()
        update(dt)
        draw(screen)
        pygame.display.flip()
    pygame.quit()

if __name__ == "__main__":
    main()
```

- `SCALED` makes `screen` a 320x180 surface and scales it to the window with nearest-neighbour filtering and
  letterboxing; mouse positions come back in logical coordinates. No manual scaling code needed.
- `vsync=1` needs hardware acceleration and `set_mode` may raise when it is unavailable: wrap it in
  `try`/`except pygame.error` and retry with `vsync=0`. Keep `clock.tick(FPS)` either way as the frame cap.
- `clock.tick()` returns milliseconds since the previous call; divide by 1000 for seconds.

Fixed step instead of variable `dt` (deterministic physics, platformers):

```python
STEP = 1 / 60
acc = 0.0
while running:
    acc += min(clock.tick(FPS) / 1000, 0.25)
    handle_events()
    while acc >= STEP:
        update(STEP)
        acc -= STEP
    draw(screen)
    pygame.display.flip()
```

### 2. Load assets once, convert them

```python
from pathlib import Path
ASSETS = Path(__file__).resolve().parent / "assets"   # works from any working directory

def load_image(name, alpha=True):
    surf = pygame.image.load(ASSETS / name)
    return surf.convert_alpha() if alpha else surf.convert()   # must run after set_mode()

player_img = load_image("player.png")
tiles_img = load_image("tiles.png")
background = load_image("bg.png", alpha=False)
```

Unconverted surfaces are blitted with a pixel-format conversion every frame, often 5-10x slower. `convert()` for
opaque images, `convert_alpha()` for transparency. Load everything at startup or level load, never inside `draw()`.

Cut a sprite sheet into frames:

```python
def slice_sheet(sheet, fw, fh):
    return [sheet.subsurface((x, y, fw, fh))
            for y in range(0, sheet.get_height(), fh)
            for x in range(0, sheet.get_width(), fw)]
run_frames = slice_sheet(load_image("player_run.png"), 16, 16)   # frame size from the user's sheet
```

### 3. Sprites and groups

```python
class Player(pygame.sprite.Sprite):
    SPEED = 90          # starting value, logical px per second
    GRAVITY = 900
    JUMP = -300

    def __init__(self, pos, frames, *groups):
        super().__init__(*groups)
        self.frames = frames
        self.frame = 0.0
        self.image = frames[0]
        self.rect = pygame.FRect(self.image.get_rect(topleft=pos))  # float position, no drift
        self.vel = pygame.Vector2(0, 0)
        self.on_ground = False

    def update(self, dt, solids):
        keys = pygame.key.get_pressed()
        self.vel.x = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
        self.vel.x *= self.SPEED
        if pygame.key.get_just_pressed()[pygame.K_SPACE] and self.on_ground:
            self.vel.y = self.JUMP
        self.vel.y = min(self.vel.y + self.GRAVITY * dt, 400)   # cap fall speed (starting value)
        move_and_collide(self, solids, dt)
        self.frame = (self.frame + 10 * dt) % len(self.frames)  # 10 fps animation
        self.image = self.frames[int(self.frame)]

all_sprites = pygame.sprite.Group()
enemies = pygame.sprite.Group()
coins = pygame.sprite.Group()
player = Player((32, 32), run_frames, all_sprites)
```

`Group.draw(surface)` blits each sprite's `image` at its `rect`. For draw order by layer or y, use
`pygame.sprite.LayeredUpdates` and set `sprite._layer` before adding (or pass `layer=`).

Note: `get_just_pressed()` reports keys pressed since the last `pygame.event.get()`. With a fixed step running 0 or
2 updates per frame, read it once per frame into a variable and consume it in the first update.

### 4. Collision

Tile/wall collision, one axis at a time (moving both axes then resolving gives corner snagging):

```python
def move_and_collide(sprite, solids, dt):
    sprite.rect.x += sprite.vel.x * dt
    for wall in solids:
        if sprite.rect.colliderect(wall):
            if sprite.vel.x > 0: sprite.rect.right = wall.left
            elif sprite.vel.x < 0: sprite.rect.left = wall.right
    sprite.rect.y += sprite.vel.y * dt
    sprite.on_ground = False
    for wall in solids:
        if sprite.rect.colliderect(wall):
            if sprite.vel.y > 0:
                sprite.rect.bottom = wall.top
                sprite.on_ground = True
            elif sprite.vel.y < 0:
                sprite.rect.top = wall.bottom
            sprite.vel.y = 0
```

`solids` is a list of `Rect`s built once from the level (one per solid tile). For big maps, check only tiles near
the sprite: compute the tile range from `sprite.rect` and look them up in a 2D grid.

Sprite vs sprite:

```python
for coin in pygame.sprite.spritecollide(player, coins, dokill=True):   # removes hit coins from all groups
    score += 1
if pygame.sprite.spritecollideany(player, enemies, collided=pygame.sprite.collide_mask):
    player_hurt()            # pixel-perfect; needs sprite.mask = pygame.mask.from_surface(sprite.image)
hits = pygame.sprite.groupcollide(bullets, enemies, True, False)  # {bullet: [enemies hit]}
```

Use rect collision by default; masks only where the shapes are irregular and the cost is acceptable (cache masks,
do not rebuild them every frame unless the image changes).

### 5. Sound and music

```python
jump_snd = pygame.mixer.Sound(ASSETS / "sfx" / "jump.ogg")
jump_snd.set_volume(0.6)                 # starting value
jump_snd.play()

pygame.mixer.music.load(ASSETS / "music" / "theme.ogg")   # streamed from disk, one track at a time
pygame.mixer.music.set_volume(0.5)
pygame.mixer.music.play(loops=-1, fade_ms=1000)
pygame.mixer.set_num_channels(16)        # default 8; raise if sounds cut each other off
```

Formats: `.ogg` for everything (required for pygbag); `.wav` is fine for short effects on desktop. Avoid `.mp3`
for sound effects. If `pygame.mixer.Sound` raises "mixer not initialized", no audio device was found: wrap audio in
`try`/`except pygame.error` and continue silently so the game still runs.

### 6. Input beyond the keyboard

```python
mx, my = pygame.mouse.get_pos()          # logical coordinates with SCALED
clicked = pygame.mouse.get_just_pressed()[0]   # left button, ce 2.5+

joysticks = {}
for event in pygame.event.get():
    if event.type == pygame.JOYDEVICEADDED:
        js = pygame.joystick.Joystick(event.device_index)
        joysticks[js.get_instance_id()] = js
    elif event.type == pygame.JOYDEVICEREMOVED:
        joysticks.pop(event.instance_id, None)
    elif event.type == pygame.JOYBUTTONDOWN and event.button == 0:
        jump_pressed = True          # button numbering differs per controller; let players rebind
    elif event.type == pygame.WINDOWFOCUSLOST:
        paused = True                # pause when the window loses focus
for js in joysticks.values():
    x = js.get_axis(0)
    if abs(x) < 0.2: x = 0.0         # deadzone, starting value
```

### 7. Packaging

Desktop with PyInstaller (`pip install pyinstaller`), run on each target OS (no cross-compiling):

```bash
pyinstaller --onefile --windowed --name MyGame --add-data "assets:assets" main.py   # macOS/Linux
pyinstaller --onefile --windowed --name MyGame --add-data "assets;assets" main.py   # Windows (';' always works there)
```

Make asset paths work both from source and from the one-file bundle:

```python
import sys
from pathlib import Path
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))  # PyInstaller unpacks to _MEIPASS
ASSETS = BASE / "assets"
```

Saves must not go next to the executable (read-only or temporary in one-file mode); use a user folder such as
`Path.home() / ".mygame"` or `platformdirs` if already a dependency. Antivirus tools sometimes flag `--onefile`
builds; `--onedir` (the default) is a fallback.

Web with pygbag (`pip install pygbag`; it bundles pygame-ce for WebAssembly):

```python
# main.py must be the entry file in the game folder
import asyncio
import pygame

async def main():
    pygame.init()
    screen = pygame.display.set_mode((320, 180))
    clock = pygame.time.Clock()
    running = True
    while running:
        dt = clock.tick(60) / 1000
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
        update(dt)
        draw(screen)
        pygame.display.flip()
        await asyncio.sleep(0)       # yield to the browser every frame, or the tab freezes
    pygame.quit()

asyncio.run(main())
```

```bash
python -m pygbag mygame/                 # serves at http://localhost:8000 for testing
python -m pygbag --archive mygame/       # build/web.zip, ready to upload to itch.io as an HTML game
```

pygbag rules: entry file named `main.py`; audio as `.ogg`; no blocking calls (`time.sleep`, `input()`, long loops
without `await`); file paths relative to `main.py`; only pure-Python packages or ones pygbag ships. The same
`async` loop runs unchanged on desktop.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Very low FPS with few sprites | Images not converted, or loaded every frame | `convert()`/`convert_alpha()` once after `set_mode` |
| `pygame.error: cannot convert without pygame.display initialized` | Converting before `set_mode` | Create the window first, then load images |
| Objects move at different speeds on different PCs | Movement per frame without `dt` | Multiply by `dt` or use a fixed step |
| Slow objects never move or jitter | Integer `Rect` truncates fractional movement | `FRect` or a `Vector2` position copied into the rect |
| Player sticks to walls or snags on corners | Resolving both axes at once | Move and resolve x, then y |
| Blurry or uneven pixels when fullscreen | Manual `transform.scale` with smoothing or odd ratios | `SCALED` flag; draw at logical resolution |
| `ImportError` or odd behaviour after installing | Both `pygame` and `pygame-ce` installed | Uninstall both, reinstall `pygame-ce` only |
| Sound delayed by ~100 ms | Large default mixer buffer | `pygame.mixer.pre_init(44100, -16, 2, 512)` before `init()` |
| New sounds cut off old ones | Only 8 mixer channels | `pygame.mixer.set_num_channels(16)` |
| Exe can't find assets | Relative paths or missing `--add-data` | `sys._MEIPASS` base path; include the folder |
| Browser tab freezes with pygbag | No `await asyncio.sleep(0)` in the loop | Async loop as above |
| No audio in the pygbag build | Non-OGG files, or played before the first click | Convert to `.ogg`; start music after a click/key |

## Done when

- [ ] Only `pygame-ce` is installed in the environment (`pip show pygame` finds nothing).
- [ ] Every image is converted once after the window exists; nothing loads inside the frame loop.
- [ ] Movement speed is the same at 30, 60 and 144 FPS (temporarily change `FPS` to test).
- [ ] Collisions resolve per axis with float positions; no wall snagging or tunnelling at max speed.
- [ ] Fullscreen (F11) and window resizing keep crisp, correctly proportioned pixels.
- [ ] The packaged build (PyInstaller exe or pygbag zip) starts on a clean machine/browser and finds all assets
      and saves.
