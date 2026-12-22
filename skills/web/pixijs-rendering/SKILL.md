---
name: pixijs-rendering
description: Render a 2D game with PixiJS v8 - async Application.init, Assets manifests and bundles, containers and render groups, sprites, spritesheets and AnimatedSprite, ticker-driven fixed-step updates, filters, culling, cleanup - plus v7 to v8 migration. Use when someone says "PixiJS game", "pixi.js v8", "Application.init", "Assets.load", "spritesheet in Pixi", "pixi ticker delta", "pixi filters slow", "upgrade pixi 7 to 8", or "app.view is undefined".
---

# PixiJS v8 Rendering

PixiJS is a renderer, not an engine: it draws a scene graph fast (WebGL or WebGPU) and leaves game logic, physics
and input to you. v8 changed initialisation to async, made only `Container` hold children, and unified loading in
`Assets`. Build the game as: load bundles, build a `world` container (render group, acts as the camera) and a `ui`
container, then run logic at a fixed step from the ticker.

## Check first

- `package.json`: `pixi.js` version. Written for **PixiJS 8.x (tested against 8.24)**. If the project is on v7
  (`@pixi/*` packages, `new Application({ ... })` without `init`, `beginFill`), read the migration table at the end
  before editing; do not mix v7 and v8 code. v6 and older: treat as v7 then migrate.
- Is there a game framework on top (e.g. a scene manager, `@pixi/react`, an engine wrapper)? Follow its patterns for
  creating the app; the rendering advice below still applies.
- Bundler: v8 is ESM-first; Vite works with no config. Assets loaded by URL go in `public/`.
- Pixel art or smooth? Pixel art needs nearest filtering set **before** textures load.
- WebGL or WebGPU: default to `preference: 'webgl'` for games today (widest device support, most filters tested);
  try `'webgpu'` only after measuring.

## Playbook

### 1. Create the application

```js
// src/main.js
import { Application, Assets, Container, TextureStyle } from 'pixi.js';

TextureStyle.defaultOptions.scaleMode = 'nearest'; // pixel art only; must run before any texture loads

const app = new Application();
await app.init({
  resizeTo: window,                               // canvas follows the window
  background: '#101018',
  antialias: false,                               // true for smooth vector art
  resolution: Math.min(window.devicePixelRatio, 2), // cap at 2: 3x phones cost 2.25x fill-rate for little gain
  autoDensity: true,                              // CSS size stays in CSS px when resolution > 1
  roundPixels: true,                              // pixel art: snap sprites to whole pixels
  preference: 'webgl',
});
document.body.appendChild(app.canvas);            // v8: app.canvas (app.view is gone)
```

Fixed design resolution (letterboxed, like a console game) instead of "show more world on bigger screens":

```js
const DESIGN_W = 320, DESIGN_H = 180;             // starting value: logical resolution
const root = new Container();
app.stage.addChild(root);
function layout() {
  const s = Math.min(app.screen.width / DESIGN_W, app.screen.height / DESIGN_H);
  const k = s >= 1 ? Math.floor(s) : s;           // integer zoom for crisp pixels when possible
  root.scale.set(k);
  root.position.set(Math.floor((app.screen.width - DESIGN_W * k) / 2),
                    Math.floor((app.screen.height - DESIGN_H * k) / 2));
}
app.renderer.on('resize', layout);
layout();
```

### 2. Load with Assets bundles

```js
const manifest = {                                // sample entries; use the user's real files
  bundles: [
    { name: 'boot', assets: [{ alias: 'logo', src: 'assets/logo.png' }] },
    { name: 'game', assets: [
      { alias: 'hero', src: 'assets/hero.json' },  // TexturePacker/Aseprite JSON -> Spritesheet
      { alias: 'tiles', src: 'assets/tiles.png' },
      { alias: 'pixel', src: 'assets/fonts/pixel.fnt' }, // bitmap font; alias = fontFamily
    ] },
  ],
};
await Assets.init({ manifest });
await Assets.loadBundle('boot');
Assets.backgroundLoadBundle('game');               // start downloading while the title screen shows
// later, when the player presses Start:
await Assets.loadBundle('game', (p) => { bar.scale.x = p; }); // resolves instantly if already loaded
```

- Reference assets by alias after loading: `Sprite.from('tiles')` or `Assets.get('hero')`.
- `Texture.from(url)` in v8 does **not** fetch; it only looks up something already loaded. Always go through
  `Assets.load`/`loadBundle` first.
- Format fallbacks: `src: 'assets/bg.{webp,png}'` lets Pixi pick the first format the browser supports.

### 3. Scene graph: world, ui, render groups

```js
const world = new Container({ isRenderGroup: true }); // camera: its transform is applied on the GPU
const ui = new Container({ isRenderGroup: true });    // HUD: never moves with the camera
root.addChild(world, ui);

world.sortableChildren = true;                      // enables zIndex ordering inside world
player.zIndex = 10;
```

Camera follow (keep the target centred, clamp to level bounds):

```js
function updateCamera(target, levelW, levelH) {
  const x = Math.max(0, Math.min(levelW - DESIGN_W, target.x - DESIGN_W / 2));
  const y = Math.max(0, Math.min(levelH - DESIGN_H, target.y - DESIGN_H / 2));
  world.position.set(-Math.round(x), -Math.round(y)); // round: no sub-pixel shimmer for pixel art
}
```

Use render groups for big subtrees that move as a whole (the world, a parallax layer, the HUD). Do not make every
small container a render group; each one is a separate draw pass.

v8 rule: only `Container` can have children. `Sprite`, `Graphics`, `Text` are leaves. Wrap them in a `Container` if
something must follow them (a name tag over a character).

### 4. Sprites, spritesheets, animation

```js
import { AnimatedSprite, Sprite, Graphics, BitmapText } from 'pixi.js';

const sheet = Assets.get('hero');                   // Spritesheet; JSON "animations" become arrays of textures
const player = new AnimatedSprite(sheet.animations.run);
player.anchor.set(0.5, 1);                          // feet at (x, y): simpler ground/sort math
player.animationSpeed = 0.15;                       // frames advanced per ticker tick (~9 fps at 60 Hz)
player.play();
world.addChild(player);

player.textures = sheet.animations.idle;            // switch animation
player.play();                                      // assigning textures stops playback

const wall = new Sprite(sheet.textures['wall.png']);
const box = new Graphics().rect(0, 0, 16, 16).fill(0xff3355).stroke({ width: 1, color: 0xffffff });
const score = new BitmapText({ text: 'Score 0', style: { fontFamily: 'pixel', fontSize: 8 } });
ui.addChild(score);
```

Use `BitmapText` for anything that changes every frame (score, timers): `Text` re-rasterises a canvas texture on
every change. Use `Text` for static labels and rich styling.

Thousands of identical small sprites (bullets, particles): `ParticleContainer` with `Particle` objects, which only
updates the properties you mark dynamic:

```js
import { ParticleContainer, Particle, Texture } from 'pixi.js';
const sparks = new ParticleContainer({ dynamicProperties: { position: true, rotation: false, color: true } });
sparks.addParticle(new Particle({ texture: Texture.from('tiles'), x: 10, y: 20 }));
world.addChild(sparks);
```

### 5. Ticker and a fixed-step update

v8 ticker callbacks receive the `Ticker` itself. `ticker.deltaMS` is milliseconds (capped at 100 ms by the default
`ticker.minFPS` of 10); `ticker.deltaTime` is a unitless ~1.0 at 60 fps. Gameplay should run at a fixed step:

```js
const STEP_MS = 1000 / 60;
let acc = 0;
app.ticker.maxFPS = 0;                              // no cap (default); set 60 to save battery on menus
app.ticker.add((ticker) => {
  acc += Math.min(ticker.deltaMS, 250);             // clamp after tab switches
  while (acc >= STEP_MS) { update(STEP_MS / 1000); acc -= STEP_MS; }
  updateCamera(player, levelW, levelH);
});
```

`AnimatedSprite` advances on the shared ticker by itself; you do not update it manually. Stop everything with
`app.ticker.stop()` on `visibilitychange` hidden and `start()` on visible.

### 6. Input

```js
app.stage.eventMode = 'static';
app.stage.hitArea = app.screen;                     // stage receives clicks on empty space
const button = new Sprite(Assets.get('logo'));
button.eventMode = 'static';                        // v8: replaces `interactive = true`
button.cursor = 'pointer';
button.on('pointertap', () => startGame());
app.stage.on('pointermove', (e) => { const p = world.toLocal(e.global); aimAt(p.x, p.y); });
```

Keyboard is not part of Pixi: use `window` `keydown`/`keyup` with `e.code`.

### 7. Filters: use sparingly

```js
import { BlurFilter, ColorMatrixFilter } from 'pixi.js';
const pause = new ColorMatrixFilter(); pause.desaturate();
world.filters = [pause, new BlurFilter({ strength: 4 })];   // pause screen
world.filters = null;                                       // remove when resuming
```

Each filtered container renders to an offscreen texture every frame. Put filters on as few, as small containers as
possible; set `filterArea` to bound the region; never put a filter on hundreds of individual sprites. Extra filters
(glow, outline, CRT) come from the separate `pixi-filters` package; install the major version matching Pixi 8.

### 8. Culling and cleanup

```js
import { extensions, CullerPlugin } from 'pixi.js';
extensions.add(CullerPlugin);                       // call before app.init
tileLayer.cullable = true;                          // skip drawing children outside the screen
```

Destroy what you remove, or GPU memory grows level after level:

```js
levelContainer.destroy({ children: true });         // sprites and containers; shared textures survive
await Assets.unloadBundle('level1');                // frees textures that only that level used
```

Never `destroy({ texture: true })` on sprites that share a spritesheet texture; unload through `Assets` instead.

### v7 to v8 migration

| v7 | v8 |
|---|---|
| `new Application({ width, height })` | `const app = new Application(); await app.init({ ... })` |
| `app.view` | `app.canvas` |
| `@pixi/sprite`, `@pixi/loaders`, ... | single `pixi.js` package (sub-path imports gone) |
| `Loader.shared.add().load()` | `Assets.load` / `Assets.loadBundle` |
| `Texture.from('url.png')` loads | `await Assets.load('url.png')` first; `Texture.from` only looks up |
| `BaseTexture` | `TextureSource` (`texture.source`) |
| `settings.SCALE_MODE = SCALE_MODES.NEAREST` | `TextureStyle.defaultOptions.scaleMode = 'nearest'` |
| `beginFill(c).drawRect(x,y,w,h).endFill()` | `.rect(x, y, w, h).fill(c)` (shape first, then fill/stroke) |
| `lineStyle(w, c)` | `.stroke({ width: w, color: c })` after the shape |
| `new Text('hi', style)` | `new Text({ text: 'hi', style })` (same for `BitmapText`) |
| `ticker.add((delta) => ...)` | `ticker.add((ticker) => ...)`; use `ticker.deltaTime` / `deltaMS` |
| `interactive = true` / `buttonMode` | `eventMode = 'static'`, `cursor = 'pointer'` |
| `DisplayObject`, children on Sprite | `Container` only holds children |
| `cacheAsBitmap = true` | `container.cacheAsTexture(true)` |
| `ParticleContainer` of Sprites | `ParticleContainer` + `addParticle(new Particle(...))` |
| `container.name` | `container.label` |
| `utils.*` helpers | removed; import the specific function or use native JS |

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `app.view` / `app.canvas` undefined, black page | Used the app before `await app.init()` | Await `init` before touching `app.renderer`, `canvas`, `stage` |
| Texture is a white/empty square | `Texture.from(url)` without loading | `await Assets.load(...)` or load the bundle first |
| Pixel art blurry | `scaleMode` set after textures loaded, or fractional root scale | Set `TextureStyle.defaultOptions.scaleMode` first; integer scale; `roundPixels: true` |
| Game speed depends on monitor Hz | Logic uses `deltaTime` per tick without a fixed step | Fixed-step accumulator on `deltaMS` |
| FPS tanks after adding glow/blur | Filters on many objects or the whole stage | Filter one container, set `filterArea`, bake effects into art |
| Score text causes stutter | `Text` re-rendered every frame | `BitmapText` |
| Memory climbs each level | Containers removed but not destroyed; textures not unloaded | `destroy({ children: true })` + `Assets.unloadBundle` |
| `addChild` on a Sprite throws/deprecated | v8 leaves cannot have children | Wrap in a `Container` |
| Clicks land in the wrong place after scaling | Using `e.global` directly as world coordinates | `world.toLocal(e.global)` |
| Very slow on old phones | `resolution: devicePixelRatio` of 3 | Cap resolution at 2 (or 1.5 on low-end) |

## Done when

- [ ] App creation is awaited and no code touches the renderer before it.
- [ ] All textures load through `Assets` (manifest/bundles); no `Texture.from(url)` on unloaded URLs.
- [ ] Gameplay speed is identical at 60 and 120+ Hz; the ticker drives a fixed-step update.
- [ ] Camera moves a render-group `world`; HUD stays fixed; clicks map correctly after window resize.
- [ ] Pixel art (if any) stays crisp at several window sizes.
- [ ] Loading and leaving a level several times does not grow memory (check DevTools Memory / `performance.memory`
      trend and the texture count via `Assets.cache`).
- [ ] No v7 APIs remain (`grep -nE "beginFill|drawRect|app\.view|interactive *=|@pixi/" src` is empty).
