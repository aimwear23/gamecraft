---
name: web-game-shipping
description: Ship a browser game - Vite production build with relative paths, asset compression (audio, images, models), mobile browser quirks (touch, safe areas, audio unlock, fullscreen, orientation, context loss), PWA/offline, hosting on itch.io and GitHub Pages, and performance on low-end phones, with a build audit script. Use when someone says "upload to itch.io", "deploy to GitHub Pages", "game works locally but not online", "blank page after build", "mobile browser", "iPhone fullscreen", "rotate to landscape", "make it a PWA", "offline", "game too big", or "slow on phones".
---

# Shipping a Web Game

A web game that runs in `npm run dev` is maybe 70% shipped. The rest is: a build that works from any subfolder,
assets small enough to load on mobile data, input and layout that survive phone browsers, and a host configured
for games. Audit the built folder with the script before every upload; it catches the mistakes that cause blank
pages and 404s.

## Check first

- Build tool: `vite.config.*` (this skill assumes **Vite 6-8**; Vite 8 uses Rolldown and renamed
  `build.rollupOptions` to `build.rolldownOptions`, old name still accepted). Other bundlers: the same rules apply,
  translate the config. Engine exports (Godot, Unity, GameMaker) produce their own folder; skip step 1 and use the
  audit, mobile and hosting steps.
- Where will it be hosted, and under which URL path? `https://user.itch.io/game` (iframe from another domain),
  `https://user.github.io/repo/` (subpath), or a root domain. This decides `base`.
- Target devices: ask the user for the weakest phone they care about. Starting assumption if unknown: a 4-year-old
  mid-range Android with 4 GB RAM and Chrome, plus a recent iPhone with Safari.
- Does the game use `SharedArrayBuffer` (threads in WASM engines)? It needs COOP/COEP headers; see Pitfalls.
- Run the audit on the current build to get a baseline:
  `python3 scripts/asset_budget.py dist --max-initial-mb 5 --max-file-mb 20`

## Playbook

### 1. Production build

```js
// vite.config.js
import { defineConfig } from 'vite';
export default defineConfig({
  base: './',                 // relative asset URLs: works on itch.io, GitHub Pages subpaths and file servers
  build: {
    sourcemap: false,         // do not ship your source (set 'hidden' if you upload maps to an error tracker)
    assetsInlineLimit: 0,     // keep every asset a real file; inlined base64 images bloat the JS
    chunkSizeWarningLimit: 2000,
  },
});
```

```bash
npm run build && npx vite preview --host   # --host: open the printed LAN URL on a phone on the same Wi-Fi
python3 scripts/asset_budget.py dist --max-initial-mb 5
```

Rules that prevent "blank page after deploy":
- Reference runtime-loaded files (loader URLs) with relative paths like `assets/hero.png`, never `/assets/...`.
- File names are case-sensitive on every host; `Hero.png` and `hero.png` are different files.
- Do not open `dist/index.html` from disk to test; `file://` blocks module scripts and fetch. Use `vite preview`.

### 2. Compress assets

Audio is usually the biggest win, then images, then models.

```bash
# effects and music, universal: AAC in .m4a plays everywhere including old Safari
ffmpeg -i jump.wav -c:a aac -b:a 96k jump.m4a          # sfx: 64-96 kbps mono is plenty (starting value)
ffmpeg -i theme.wav -c:a aac -b:a 128k theme.m4a       # music: 128 kbps stereo (starting value)
# or Ogg Vorbis + MP3 pair when the engine accepts a fallback list (Phaser, Howler)
ffmpeg -i theme.wav -c:a libvorbis -q:a 4 theme.ogg
ffmpeg -i theme.wav -c:a libmp3lame -q:a 4 theme.mp3
# images: lossless PNG optimisation for pixel art, WebP for painted/photo art
oxipng -o 4 --strip safe sprites.png
cwebp -q 80 background.png -o background.webp
```

- Pack many small sprites into atlases (fewer requests, fewer draw calls; also keeps itch.io under 1000 files).
- Keep textures at most 2048 px on a side for mobile; 4096 textures can fail or evict on low-memory phones.
- 3D models: compress with glTF-Transform (Meshopt + KTX2); see the `threejs-assets` skill.
- Fonts: ship `.woff2` subsets, not full `.ttf` families.
- Hosts compress text (JS/CSS/JSON) with gzip or Brotli automatically; already-compressed files (PNG, M4A, GLB with
  Meshopt) do not shrink further, so their raw size is what players download.

Load in stages: title-screen assets first (the audit's "first load" figure), level assets behind the title screen
or per level, music streamed via an `<audio>` element or loaded after the game starts.

### 3. Mobile browser essentials

```html
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<style>
  html, body { margin: 0; height: 100%; overflow: hidden; background: #000;
               overscroll-behavior: none; -webkit-user-select: none; user-select: none;
               -webkit-touch-callout: none; -webkit-tap-highlight-color: transparent; }
  #game { position: fixed; inset: 0; width: 100vw; height: 100dvh; touch-action: none; }
  .hud { padding: env(safe-area-inset-top) env(safe-area-inset-right)
                  env(safe-area-inset-bottom) env(safe-area-inset-left); }  /* keep buttons out of the notch */
  #rotate { display: none; }
  @media (orientation: portrait) and (pointer: coarse) { #rotate { display: grid; } } /* landscape-only games */
</style>
```

```js
// block long-press menus and pinch/double-tap zoom on the game surface
const surface = document.getElementById('game');
surface.addEventListener('contextmenu', (e) => e.preventDefault());
document.addEventListener('gesturestart', (e) => e.preventDefault()); // iOS pinch (non-standard event)

// fullscreen + orientation lock: only from a user gesture, and only where supported
async function enterFullscreen() {
  const el = document.documentElement;
  if (!document.fullscreenElement && el.requestFullscreen) {
    try { await el.requestFullscreen({ navigationUI: 'hide' }); } catch { /* denied or unsupported */ }
  }
  try { await screen.orientation?.lock?.('landscape'); } catch { /* iOS and desktop: not supported */ }
}
playButton.addEventListener('click', enterFullscreen);
```

Platform facts that drive these choices:
- iPhone Safari has no Fullscreen API for normal elements (iPad has it). The closest is "Add to Home Screen" with a
  web manifest (`display: fullscreen` behaves as standalone). Design the layout so the browser bars do not hide UI:
  use `100dvh`, not `100vh`.
- `screen.orientation.lock()` works only in fullscreen on Android Chrome. Always keep a "rotate your device"
  overlay as the fallback.
- Audio: create/resume the `AudioContext` inside the first tap (engines like Phaser and Howler do this). On iPhone
  the hardware silent switch mutes Web Audio; mention it in a settings or help screen.
- Pause on `visibilitychange` (hidden): stop the loop and suspend audio. Phones kill or freeze background tabs; save
  progress on `pagehide`, not `beforeunload` (unreliable on mobile).
- WebGL context loss happens on phones under memory pressure. Handle it:
  `canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); pauseGame(); })` and rebuild GPU
  resources on `webglcontextrestored` (engines like three.js and Pixi restore most state; custom GL code must
  recreate its buffers and textures).
- Virtual controls: put them in DOM or canvas with large hit areas (at least 44x44 CSS px), driven by pointer events
  with `setPointerCapture`; support several simultaneous pointers (move + jump).

### 4. Performance on low-end phones

Measure first: Android via `chrome://inspect` remote DevTools (Performance panel), iPhone via Safari Web Inspector
over USB. Then, in order of payoff:
1. Cap render resolution: `devicePixelRatio` at most 2, and offer 1 or 1.5 on a "low quality" setting. Fill rate is
   the usual bottleneck on phones.
2. Remove per-frame allocations in the game loop (no new arrays/objects/closures per entity per frame); GC pauses
   show as periodic hitches.
3. Batch: atlases for 2D, `InstancedMesh`/merged geometry for 3D; keep draw calls low (under ~150 for 3D mobile).
4. Cut expensive effects first on mobile: real-time shadows, post-processing, full-screen filters, many lights.
5. If 60 fps is out of reach, lock rendering to 30 fps (skip every other rAF) with the fixed-step simulation
   unchanged; a steady 30 feels better than a jittery 45.
6. Detect weak devices conservatively (`navigator.hardwareConcurrency <= 4`, `navigator.deviceMemory <= 4` where
   available) only to choose defaults; always let players change quality.

### 5. Hosting on itch.io

1. `npm run build`, then zip the **contents** of `dist/` so `index.html` is at the zip root (not `dist/index.html`):
   `cd dist && zip -r ../game-web.zip . && cd ..`
2. itch.io project: Kind of project "HTML", upload the zip, tick "This file will be played in the browser".
3. Embed options: set the viewport size to the game's design resolution (or a multiple), enable "Fullscreen
   button", enable "Mobile friendly" if it works on phones (mobile visitors then always get the fullscreen launch
   mode), and choose orientation. If the engine needs `SharedArrayBuffer`, enable that experimental option in the
   embed settings.
4. Limits checked by the audit script: at most 1000 files, 500 MB extracted, 200 MB per file, 240-character paths,
   case-sensitive names.
5. Test the uploaded page in a private window on desktop and a phone before publishing.

The game runs in an iframe on a different domain than itch.io itself: `localStorage` works but may be partitioned
or cleared by privacy settings, so offer an export/import save code for long games.

### 6. Hosting on GitHub Pages

Set `base: './'` (works everywhere) or `'/<repo>/'`. In the repository settings, Pages > Source: "GitHub Actions",
then add:

```yaml
# .github/workflows/deploy.yml
name: Deploy to GitHub Pages
on:
  push: { branches: [main] }
  workflow_dispatch:
permissions: { contents: read, pages: write, id-token: write }
concurrency: { group: pages, cancel-in-progress: true }
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: { name: github-pages, url: '${{ steps.deployment.outputs.page_url }}' }
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-node@v7
        with: { node-version: lts/*, cache: npm }
      - run: npm ci
      - run: npm run build
      - uses: actions/configure-pages@v6
      - uses: actions/upload-pages-artifact@v5
        with: { path: ./dist }
      - id: deployment
        uses: actions/deploy-pages@v5
```

These were the current major versions in late 2026; bump them if a newer major exists. GitHub Pages cannot set
custom headers, so it cannot serve COOP/COEP for `SharedArrayBuffer` (use Netlify/Cloudflare Pages `_headers`, or
a service-worker header shim).

### 7. PWA and offline (self-hosted only)

Installable, offline-capable builds need a web manifest and a service worker with a precache list that changes
every build. The full manifest, service worker and update flow are in
[references/pwa-offline.md](references/pwa-offline.md). Fill the precache list after each build with:

```bash
python3 scripts/make_precache.py dist [--exclude 'assets/music/*'] [--dry-run]
```

It replaces `__BUILD_VERSION__` and `__PRECACHE_LIST__` in `dist/sw.js`, so a new build always installs a new
worker. Register the worker only in production (`import.meta.env.PROD`); the unprocessed `public/sw.js` is not
valid JavaScript until the script runs.

### Scripts

- `python3 scripts/asset_budget.py <dist> [--max-file-mb N] [--max-total-mb N] [--max-initial-mb N] [--no-itch] [--json]`
  sizes by category with gzip estimates, largest files, absolute-URL and letter-case problems, WAV/source maps,
  itch.io limits. Exit 1 on any FAIL.
- `python3 scripts/make_precache.py <dist> [--exclude GLOB] [--dry-run]` fills the service worker precache list.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Blank page on itch.io/GitHub Pages, 404s for `/assets/...` | Absolute base `/` | `base: './'`; the audit flags absolute URLs |
| Works on Windows/macOS dev, 404 online | Letter case differs between code and file name | Match case exactly; audit checks index.html refs |
| itch.io shows a file listing or "index.html not found" | Zipped the `dist` folder instead of its contents | Zip from inside `dist/` |
| No sound on phones until second tap, or never | AudioContext not resumed in a gesture; iOS silent switch | Resume in first `pointerdown`; tell players about the switch |
| Page scrolls/zooms while playing | Missing `touch-action: none` / viewport meta | Add both; prevent `gesturestart` on iOS |
| Bottom UI hidden behind browser bar or home indicator | `100vh` and no safe-area padding | `100dvh` and `env(safe-area-inset-*)` with `viewport-fit=cover` |
| Fullscreen button does nothing on iPhone | No element Fullscreen API on iPhone Safari | Hide the button there; suggest Add to Home Screen |
| Orientation lock throws | Not fullscreen, or iOS/desktop | Wrap in try/catch; show rotate overlay |
| Game freezes after switching apps on Android | WebGL context lost | Handle `webglcontextlost`/`restored` |
| "SharedArrayBuffer is not defined" online | Host lacks COOP/COEP headers | itch.io SharedArrayBuffer option, or a host with custom headers |
| Old version keeps loading after deploy | Service worker cache never updated | Versioned `sw.js` via `make_precache.py`; network-first for the page |
| Choppy on phones, fine on desktop | Full DPR rendering, effects, GC churn | Cap DPR, quality setting, remove per-frame allocations |

## Done when

- [ ] `asset_budget.py dist` exits 0 with the agreed budgets (and itch.io checks if publishing there).
- [ ] The production build runs from `vite preview` and from the real host URL with no console errors and no 404s.
- [ ] Tested on at least one real Android phone and one iPhone: touch controls, audio after first tap, layout clear
      of notches and browser bars, correct orientation behaviour, resume after switching apps.
- [ ] Holds its target frame rate on the weakest agreed device (measured with remote DevTools), with a quality
      setting available.
- [ ] itch.io page: zip root has `index.html`, viewport/fullscreen/mobile options set, tested in a private window.
- [ ] For PWA builds: installs, starts offline, and picks up a new build after reload.
