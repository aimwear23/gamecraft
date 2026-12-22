---
name: phaser-scenes
description: Set up and structure a Phaser game - Vite project, game config, Scale Manager, scenes and passing data between them, loader with progress bar and asset packs, animations, cameras - for Phaser 3.90 and Phaser 4. Use when someone says "new Phaser game", "Phaser scene", "switch scenes", "pass data to scene", "loading screen", "asset pack", "Phaser scale mode", "camera follow", "Phaser with Vite", or "upgrade to Phaser 4".
---

# Phaser Scenes and Project Setup

Phaser games are a set of scenes run by one `Phaser.Game`. Getting the skeleton right early (a Boot scene that loads
the loading-bar art, a Preloader that loads everything else from a pack file, gameplay and UI as separate scenes
that talk through events or the registry) avoids most of the "my scene restarted with stale state" and "assets are
404 in production" bugs later.

## Check first

- Read `package.json`: which `phaser` version? This skill is written for **Phaser 3.90** and **Phaser 4.3** (current
  stable, released December 2026). Everything below runs on both unless marked "Phaser 4" or "Phaser 3". For
  3.60-3.88 the scene/loader/camera code is the same; below 3.60 there is no `preFX`/`postFX` and no `EXPAND` scale
  mode. If the user asks to upgrade, read the Phaser 4 section at the end before changing anything.
- Bundler: look for `vite.config.*`. If there is none and the project is a bare `index.html` with a `<script>` tag
  for `phaser.min.js`, keep that style or offer to move to Vite (step 1); do not mix both.
- Where do assets live? With Vite, files the Phaser loader fetches by URL must be in `public/` (copied as-is). Files
  imported in JS (`import url from './hero.png'`) get hashed names; both work, but pick one convention per project.
- JavaScript or TypeScript? Phaser ships its own types (`types/phaser.d.ts`); no `@types` package is needed.
- Get the game's base resolution and art style (pixel art or smooth) from the user. Starting value if none:
  320x180 pixel art or 1280x720 smooth.

## Playbook

### 1. Vite project

Fastest path is the official scaffolder (`npm create @phaserjs/game@latest`, pick Vite). Manual setup:

```bash
npm create vite@latest my-game -- --template vanilla   # or vanilla-ts
cd my-game && npm install phaser && npm install
```

```js
// vite.config.js
import { defineConfig } from 'vite';
export default defineConfig({
  base: './',                       // relative URLs so the build works in a subfolder (itch.io, GitHub Pages)
  build: { chunkSizeWarningLimit: 2000 }, // Phaser alone is ~1.2 MB minified; the default warning is noise
  server: { port: 8080 },
});
```

Layout:

```
index.html            <div id="game"></div> + <script type="module" src="/src/main.js">
public/assets/        images, audio, pack.json, tilemaps (loaded by URL: 'assets/...')
src/main.js           game config
src/scenes/Boot.js  Preloader.js  Game.js  UI.js  GameOver.js
```

### 2. Game config

```js
// src/main.js
import Phaser from 'phaser';
import { Boot } from './scenes/Boot.js';
import { Preloader } from './scenes/Preloader.js';
import { Game } from './scenes/Game.js';
import { UI } from './scenes/UI.js';
import { GameOver } from './scenes/GameOver.js';

const config = {
  type: Phaser.AUTO,                // WebGL, falls back to Canvas (Phaser 4 deprecates Canvas: prefer WEBGL there)
  parent: 'game',
  backgroundColor: '#1d1d1d',
  pixelArt: true,                   // nearest-neighbour textures + roundPixels; remove for smooth art
  scale: {
    mode: Phaser.Scale.FIT,         // keep aspect ratio, letterbox
    autoCenter: Phaser.Scale.CENTER_BOTH,
    width: 320,                     // starting value: logical resolution
    height: 180,
  },
  physics: { default: 'arcade', arcade: { gravity: { x: 0, y: 0 }, debug: false } },
  scene: [Boot, Preloader, Game, UI, GameOver], // first entry starts automatically
};

const game = new Phaser.Game(config);
export default game;
```

Scale mode choice, one line each:
- `FIT`: fixed design resolution, letterboxed. Default for most games.
- `EXPAND` (3.80+): fixed height or width, the canvas grows to fill the other axis; show more world on wide screens.
- `RESIZE`: canvas equals the parent size; you lay out everything yourself on `this.scale.on('resize', ...)`.
- `ENVELOP`: fill and crop. Rarely right for games (UI gets cut off).

Pixel-perfect integer scaling (FIT uses fractional scale, which makes pixel widths uneven): use `mode: NONE` and set
the zoom yourself.

```js
// replace the scale block above with:
scale: { mode: Phaser.Scale.NONE, width: 320, height: 180, autoCenter: Phaser.Scale.CENTER_BOTH },
// then after creating the game:
const fitZoom = () => game.scale.setZoom(Math.max(1, Math.floor(
  Math.min(window.innerWidth / 320, window.innerHeight / 180))));
window.addEventListener('resize', fitZoom);
fitZoom();
```

### 3. Boot and Preloader with an asset pack

Boot loads only what the loading screen needs (via the scene `pack` payload, which loads before `preload`).
Preloader shows a bar and loads the rest from one JSON file, so adding an asset never means editing code.

```js
// src/scenes/Boot.js
import Phaser from 'phaser';
export class Boot extends Phaser.Scene {
  constructor() {
    super({ key: 'Boot', pack: { files: [
      { type: 'image', key: 'loading-frame', url: 'assets/ui/loading-frame.png' },
    ] } });
  }
  create() {
    this.registry.set('settings', { music: 0.6, sfx: 1 }); // global defaults (sample values)
    this.scene.start('Preloader');
  }
}
```

```js
// src/scenes/Preloader.js
import Phaser from 'phaser';
export class Preloader extends Phaser.Scene {
  constructor() { super('Preloader'); }
  preload() {
    const { width, height } = this.scale;
    this.add.image(width / 2, height / 2, 'loading-frame');
    const bar = this.add.rectangle(width / 2 - 100, height / 2, 0, 8, 0xffffff).setOrigin(0, 0.5);
    this.load.on('progress', (p) => { bar.width = 200 * p; });
    this.load.on('loaderror', (file) => console.error('Failed to load', file.key, file.url));
    this.load.pack('main-pack', 'assets/pack.json', 'main'); // third arg = section in the file
  }
  create() {
    this.anims.create({
      key: 'hero-run',
      frames: this.anims.generateFrameNumbers('hero', { start: 0, end: 5 }),
      frameRate: 10, repeat: -1,
    });
    this.scene.start('Game', { level: 1 });
  }
}
```

```json
// public/assets/pack.json  (sample keys; use the user's real files)
{
  "main": {
    "files": [
      { "type": "spritesheet", "key": "hero", "url": "assets/hero.png",
        "frameConfig": { "frameWidth": 16, "frameHeight": 16 } },
      { "type": "atlas", "key": "ui", "textureURL": "assets/ui.png", "atlasURL": "assets/ui.json" },
      { "type": "audio", "key": "jump", "url": ["assets/sfx/jump.ogg", "assets/sfx/jump.mp3"] },
      { "type": "tilemapTiledJSON", "key": "level1", "url": "assets/maps/level1.json" },
      { "type": "bitmapFont", "key": "pixel", "textureURL": "assets/fonts/pixel.png",
        "fontDataURL": "assets/fonts/pixel.xml" }
    ]
  }
}
```

Animations live in the global `this.anims` manager, so create them once (in Preloader), not in every
`Game.create()`, or you get "animation key already exists" warnings on restart. Aseprite exports:
`this.load.aseprite('knight', png, json)` then `this.anims.createFromAseprite('knight')`.

### 4. Scenes and passing data

```js
// src/scenes/Game.js
import Phaser from 'phaser';
export class Game extends Phaser.Scene {
  constructor() { super('Game'); }

  init(data) {                     // runs on every start/restart, before preload/create
    this.level = data.level ?? 1;  // reset ALL per-run state here, not in the constructor
    this.score = 0;
  }

  create() {
    this.scene.launch('UI');       // run the HUD in parallel, drawn on top (later in list = on top)
    this.player = this.physics.add.sprite(160, 90, 'hero').play('hero-run');
    this.cursors = this.input.keyboard.createCursorKeys();

    this.events.once(Phaser.Scenes.Events.SHUTDOWN, () => {
      this.scene.stop('UI');       // clean up anything that outlives this scene
    });
  }

  addScore(n) {
    this.score += n;
    this.events.emit('score-changed', this.score);
  }

  update(time, delta) {            // delta in ms; Arcade bodies move themselves
    if (this.cursors.left.isDown) this.player.setVelocityX(-80);
    else if (this.cursors.right.isDown) this.player.setVelocityX(80);
    else this.player.setVelocityX(0);
  }

  lose() {
    this.cameras.main.fadeOut(300);
    this.cameras.main.once(Phaser.Cameras.Scene2D.Events.FADE_OUT_COMPLETE, () => {
      this.scene.start('GameOver', { score: this.score, level: this.level });
    });
  }
}
```

```js
// src/scenes/UI.js
import Phaser from 'phaser';
export class UI extends Phaser.Scene {
  constructor() { super('UI'); }
  create() {
    const label = this.add.text(4, 4, 'Score: 0');
    const game = this.scene.get('Game');
    const onScore = (s) => label.setText(`Score: ${s}`);
    game.events.on('score-changed', onScore);
    this.events.once(Phaser.Scenes.Events.SHUTDOWN, () => game.events.off('score-changed', onScore));
  }
}
```

Which mechanism, one line each:
- `scene.start(key, data)`: stop this scene, start another; data arrives in `init(data)`.
- `scene.restart(data)`: same scene again; again only `init` resets state.
- `scene.launch(key, data)`: run another scene in parallel (HUD, pause overlay).
- `scene.pause()/resume()` vs `sleep()/wake()`: pause stops update but keeps rendering; sleep stops both.
- Events on the other scene's `events` emitter: live updates (score, health). Always `off` on SHUTDOWN.
- `this.registry` (game-wide data manager): settings and save data shared by all scenes;
  `this.registry.events.on('changedata-music', (parent, value) => ...)`.

Pause overlay: `this.scene.pause(); this.scene.launch('Pause');` and in Pause `this.scene.resume('Game');
this.scene.stop();`.

### 5. Cameras

```js
const cam = this.cameras.main;
cam.setBounds(0, 0, map.widthInPixels, map.heightInPixels); // never show outside the level
cam.startFollow(this.player, true, 0.1, 0.1);  // roundPixels=true, lerp 0.1 (starting value, 1 = rigid)
cam.setDeadzone(40, 24);                       // player moves freely inside this box (starting value)
cam.shake(120, 0.008);                         // ms, intensity (starting values)
this.physics.world.setBounds(0, 0, map.widthInPixels, map.heightInPixels);

const mini = this.cameras.add(240, 4, 76, 44).setZoom(0.2).setName('mini');
mini.ignore(this.uiLayer);                     // cameras render every object unless told to ignore it
```

HUD text that should not scroll: put it in the UI scene (cleanest) or call `setScrollFactor(0)` on it.

### 6. Audio and input unlock

Phaser unlocks Web Audio on the first pointer/key event automatically. Starting music in `create()` of the first
scene can still be silent on mobile: check `this.sound.locked` and wait for
`this.sound.once(Phaser.Sound.Events.UNLOCKED, () => music.play())`. Respect the registry settings:
`this.sound.play('jump', { volume: this.registry.get('settings').sfx })`.

### 7. Phaser 4 differences that touch this skill

Phaser 4 (April 2026) keeps scenes, loader, Scale Manager, input, cameras (scroll/zoom/rotation), Arcade and Matter
the same. What changes:
- Rendering pipelines are replaced by render nodes; custom WebGL pipelines must be rewritten.
- FX and masks are one Filter system: `sprite.enableFilters(); sprite.filters.internal.addGlow(0xffffff)`; cameras
  have `camera.filters` too. Phaser 3's `sprite.preFX.addGlow()` / `postFX` / `BitmapMask` do not exist; use the
  `Mask` filter. Bloom/Shine/Circle FX were removed.
- `setTintFill(c)` becomes `setTint(c).setTintMode(Phaser.TintModes.FILL)`.
- `roundPixels` defaults to `false` (still turned on by `pixelArt: true`).
- `Mesh`, `Plane`, `Geom.Point` (use `Phaser.Math.Vector2`) and `Math.PI2` are gone; `Math.TAU` is now 2π.
- Lights: `sprite.setLighting(true)` replaces `setPipeline('Light2D')`.
- New: `this.load.atlasPCT()` compact atlases, `SpriteGPULayer`/`TilemapGPULayer` for huge static scenes.
- Canvas renderer is deprecated; set `type: Phaser.WEBGL` for new Phaser 4 projects.

Upgrade procedure: grep for `preFX`, `postFX`, `setPipeline`, `setTintFill`, `BitmapMask`, `Geom.Point`,
`PI2`, `Mesh`; fix those; then run every scene once and watch the console.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Score/enemies carry over after `scene.restart()` | State set in constructor or as class fields | Reset everything in `init(data)` |
| Listener fires twice after restarting | `on()` added in `create()` and never removed | `off` in a `SHUTDOWN` handler, or use `once` |
| "Texture key already in use" / "animation key exists" warnings | Loading or creating anims in a scene that restarts | Load and create anims once in Preloader |
| Assets 404 after `npm run build` | Files outside `public/` loaded by URL, or absolute `/assets` with a subfolder host | Put loader files in `public/`, use `base: './'` and relative URLs |
| Pixel art blurry or uneven pixel widths | `pixelArt` off, or FIT with a fractional zoom | `pixelArt: true`; integer zoom via `setZoom` |
| Black screen, no error | Scene key typo in `scene.start` | Keys are case-sensitive; log `this.scene.manager.keys` |
| HUD scrolls with the world | HUD drawn by the main camera | Separate UI scene or `setScrollFactor(0)` |
| `this.scene.get('Game')` events never arrive | UI launched before Game's emitter exists, or Game restarted (new listeners needed) | Subscribe in UI's `create()` after Game launched it; re-launch UI on Game restart |
| No music on mobile | Played before audio unlock | Wait for `Phaser.Sound.Events.UNLOCKED` when `this.sound.locked` |
| `preFX is undefined` after upgrading | Phaser 4 removed FX | Use `enableFilters()` and `filters.internal.add...` |

## Done when

- [ ] `npm run dev` starts with no console errors or warnings; `npm run build && npx vite preview` works too.
- [ ] The built game loads from a subfolder URL (simulating itch.io/GitHub Pages) with no 404s in the Network tab.
- [ ] Every asset is listed in the pack file (or loaded in Preloader); the progress bar reaches 100%.
- [ ] Restarting the game scene (die and retry several times) resets state and does not duplicate listeners,
      sounds or HUD text.
- [ ] The game scales correctly in portrait, landscape and desktop windows, with crisp pixels if pixel art.
- [ ] Phaser version in `package.json` matches the APIs used (no `preFX` on Phaser 4, no `enableFilters` on 3).
