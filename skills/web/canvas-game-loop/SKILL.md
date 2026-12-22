---
name: canvas-game-loop
description: Build a plain HTML5 Canvas 2D game with no engine - fixed-step loop, crisp devicePixelRatio scaling, keyboard/pointer/gamepad input, pause on tab hide, audio unlock. Use when someone says "vanilla JS game", "canvas game loop", "requestAnimationFrame game", "no framework", "pixel art canvas is blurry", "game runs faster on 144Hz", or "sound won't play until I click".
---

# Canvas Game Loop (no library)

A canvas game needs five things an engine normally hides: a loop whose speed does not depend on the monitor's
refresh rate, a back buffer that stays sharp on high-DPI screens, input that is read once per simulation step,
a pause when the tab is hidden, and an audio context that starts on the first user gesture. The core idea is to
separate simulation (fixed 1/60 s steps) from drawing (once per display frame, interpolated).

## Check first

- Written for evergreen browsers as of 2026 (Chrome/Edge 120+, Firefox 120+, Safari 17+). Everything here is
  standard DOM; no build step needed. If the project must run on older Safari (<15.4), drop `structuredClone` and
  `devicePixelContentBoxSize` (the fallback below already handles the latter).
- Is there already a loop? Search for `requestAnimationFrame`, `setInterval`, `setTimeout(` driving updates.
  Replace a `setInterval` loop; keep the existing entity code and call it from `update(dt)`.
- Pixel art or smooth art? Pixel art uses a low-resolution back buffer with integer scaling. Smooth vector-ish
  art draws straight to the full-resolution canvas with a transform. Ask if unclear.
- Logical resolution: take it from the user's art (tile size x tiles). If none is given, use 320x180 as a starting
  value (scales cleanly to 720p, 1080p, 1440p, 4K).
- Bundled with Vite or served as plain files? Gamepad API and some audio features need a secure context
  (HTTPS or `localhost`); `file://` breaks `fetch` for assets. Serve with any static server.

## Playbook

### 1. Page and CSS

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <style>
    html, body { margin: 0; height: 100%; background: #000; overflow: hidden; }
    canvas { display: block; width: 100vw; height: 100dvh; touch-action: none;
             image-rendering: pixelated; /* only matters for the CSS fallback path */ }
  </style>
</head>
<body>
  <canvas id="game" tabindex="0"></canvas>
  <script type="module" src="./main.js"></script>
</body>
</html>
```

`touch-action: none` stops the browser from scrolling or zooming when the player drags on the canvas.

### 2. Crisp scaling with devicePixelRatio

Size the canvas backing store in real device pixels, then draw the low-res back buffer at the largest integer scale
that fits. `ResizeObserver` with `device-pixel-content-box` gives exact device pixels (no rounding blur); Safari
lacks it, so fall back to `contentRect * devicePixelRatio`.

```js
const VIEW_W = 320, VIEW_H = 180;               // starting value: logical resolution
const canvas = document.getElementById('game');
const ctx = canvas.getContext('2d', { alpha: false });
const view = new OffscreenCanvas(VIEW_W, VIEW_H); // low-res back buffer; all game drawing goes here
const vctx = view.getContext('2d');

let scale = 1, offX = 0, offY = 0;
function resize(deviceW, deviceH) {
  canvas.width = deviceW;                          // resizing resets context state...
  canvas.height = deviceH;
  ctx.imageSmoothingEnabled = false;               // ...so set this after every resize
  scale = Math.max(1, Math.floor(Math.min(deviceW / VIEW_W, deviceH / VIEW_H)));
  offX = Math.floor((deviceW - VIEW_W * scale) / 2);
  offY = Math.floor((deviceH - VIEW_H * scale) / 2);
}
const ro = new ResizeObserver(([entry]) => {
  const box = entry.devicePixelContentBoxSize?.[0];
  resize(box ? box.inlineSize : Math.round(entry.contentRect.width * devicePixelRatio),
         box ? box.blockSize  : Math.round(entry.contentRect.height * devicePixelRatio));
});
try { ro.observe(canvas, { box: 'device-pixel-content-box' }); }
catch { ro.observe(canvas); }                      // Safari: content-box only
```

In the fallback path a DPR change (window dragged to another monitor, browser zoom) does not resize the element, so
also listen for it:

```js
function watchDpr() {
  matchMedia(`(resolution: ${devicePixelRatio}dppx)`).addEventListener('change', () => {
    const r = canvas.getBoundingClientRect();
    resize(Math.round(r.width * devicePixelRatio), Math.round(r.height * devicePixelRatio));
    watchDpr();                                    // the query is for one exact DPR; re-arm
  }, { once: true });
}
watchDpr();
```

Present the back buffer once per frame:

```js
function present() {
  ctx.fillStyle = '#000';
  ctx.fillRect(0, 0, canvas.width, canvas.height); // letterbox bars
  ctx.drawImage(view, offX, offY, VIEW_W * scale, VIEW_H * scale);
}
```

Smooth art instead of pixel art: skip `view`, and before drawing each frame call
`ctx.setTransform(s, 0, 0, s, offX, offY)` with a non-integer `s = Math.min(w / VIEW_W, h / VIEW_H)`, then draw in
logical coordinates. Text and vector shapes stay sharp because the backing store is device-resolution.

### 3. Fixed-step loop with interpolation

```js
const STEP = 1 / 60;        // simulation rate; physics and gameplay tuning assume this
const MAX_FRAME = 0.25;     // clamp: after a stall, run at most 15 steps instead of hundreds
let last = 0, acc = 0, rafId = 0;

function frame(now) {
  rafId = requestAnimationFrame(frame);
  const dt = Math.min(MAX_FRAME, Math.max(0, (now - last) / 1000));
  last = now;
  acc += dt;
  input.pollGamepads();
  while (acc >= STEP) {
    update(STEP);           // game logic only ever sees a constant dt
    input.endStep();        // clear "pressed this step" flags after a step consumed them
    acc -= STEP;
  }
  render(acc / STEP);       // alpha in [0,1): how far we are between the last two states
  present();
}
function start() { last = performance.now(); acc = 0; rafId = requestAnimationFrame(frame); }
function stop()  { cancelAnimationFrame(rafId); }
start();
```

Interpolate positions in `render` so motion is smooth on 120/144 Hz displays:

```js
// each entity keeps prevX/prevY, copied at the top of update()
function update(dt) {
  for (const e of entities) { e.prevX = e.x; e.prevY = e.y; e.step(dt); }
}
function render(alpha) {
  vctx.clearRect(0, 0, VIEW_W, VIEW_H);
  for (const e of entities) {
    const x = e.prevX + (e.x - e.prevX) * alpha;
    const y = e.prevY + (e.y - e.prevY) * alpha;
    vctx.drawImage(e.image, Math.round(x), Math.round(y)); // round: pixel art never draws between pixels
  }
}
```

Set `prevX = x` when teleporting or spawning, or the entity smears across the screen for one frame.

### 4. Input read per step

Use `KeyboardEvent.code` (physical key, layout-independent: WASD stays WASD on AZERTY). Track held keys plus
edge-triggered presses.

```js
const GAME_KEYS = new Set(['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Space','KeyW','KeyA','KeyS','KeyD']);
const input = {
  down: new Set(), pressed: new Set(),
  pointer: { x: 0, y: 0, down: false, pressed: false },
  pad: null,
  isDown(code) { return this.down.has(code); },
  wasPressed(code) { return this.pressed.has(code); },
  endStep() { this.pressed.clear(); this.pointer.pressed = false; },
  clear() { this.down.clear(); this.pressed.clear(); this.pointer.down = false; },
  pollGamepads() {
    // Chrome returns snapshots: call getGamepads() every frame, never cache the Gamepad object
    this.pad = navigator.getGamepads?.().find(p => p && p.connected) ?? null;
  },
};
addEventListener('keydown', e => {
  if (GAME_KEYS.has(e.code)) e.preventDefault();  // stop arrows/space scrolling the page
  if (!e.repeat) input.pressed.add(e.code);        // OS key-repeat must not re-trigger "pressed"
  input.down.add(e.code);
});
addEventListener('keyup', e => input.down.delete(e.code));
addEventListener('blur', () => input.clear());     // alt-tab while holding a key leaves it "stuck" otherwise
```

Pointer events cover mouse, touch and pen with one code path. Convert to logical coordinates through the same
scale and offset used in `present()`:

```js
function toLogical(e) {
  const r = canvas.getBoundingClientRect();
  const dx = (e.clientX - r.left) * (canvas.width / r.width);   // CSS px -> device px
  const dy = (e.clientY - r.top) * (canvas.height / r.height);
  return { x: (dx - offX) / scale, y: (dy - offY) / scale };
}
canvas.addEventListener('pointerdown', e => {
  canvas.setPointerCapture(e.pointerId);           // keep getting moves even if the finger leaves the canvas
  Object.assign(input.pointer, toLogical(e), { down: true, pressed: true });
});
canvas.addEventListener('pointermove', e => Object.assign(input.pointer, toLogical(e)));
canvas.addEventListener('pointerup', () => { input.pointer.down = false; });
canvas.addEventListener('pointercancel', () => { input.pointer.down = false; });
```

Gamepad, "standard" mapping (`pad.mapping === 'standard'`): `buttons[0]` bottom face (A/Cross), `buttons[1]` right
face, `buttons[9]` Start, `buttons[12..15]` d-pad up/down/left/right, `axes[0..1]` left stick.

```js
const DEADZONE = 0.2; // starting value; cheap pads drift up to ~0.15
function moveAxis() {
  let x = 0, y = 0;
  if (input.isDown('ArrowLeft') || input.isDown('KeyA')) x -= 1;
  if (input.isDown('ArrowRight') || input.isDown('KeyD')) x += 1;
  if (input.isDown('ArrowUp') || input.isDown('KeyW')) y -= 1;
  if (input.isDown('ArrowDown') || input.isDown('KeyS')) y += 1;
  const p = input.pad;
  if (p) {
    const ax = p.axes[0] ?? 0, ay = p.axes[1] ?? 0;
    if (Math.hypot(ax, ay) > DEADZONE) { x += ax; y += ay; }
    if (p.buttons[14]?.pressed) x -= 1;
    if (p.buttons[15]?.pressed) x += 1;
  }
  const len = Math.hypot(x, y);
  return len > 1 ? { x: x / len, y: y / len } : { x, y }; // diagonal is not faster
}
```

Browsers only expose a gamepad after the player presses a button on it while the page has focus. Show
"Press any button" rather than assuming none is connected. For "pressed this step" on a pad, store last step's
`buttons[i].pressed` and compare.

### 5. Pause when the tab is hidden

Browsers throttle hidden tabs anyway, but stopping explicitly avoids a giant catch-up step on return, keeps audio
quiet and releases held keys.

```js
document.addEventListener('visibilitychange', () => {
  if (document.hidden) { stop(); input.clear(); audio.ctx.suspend(); }
  else { audio.ctx.resume(); start(); }            // start() resets `last`, so dt is small
});
```

This is separate from the in-game pause menu: hidden = freeze everything; paused = keep rendering the menu.
When showing a pause menu, simply skip `update()` but keep calling `render()`.

### 6. Audio unlock on first gesture

An `AudioContext` created before a user gesture starts `suspended`. Create it at load (so you can decode sounds
early), and `resume()` it inside the first pointer or key handler.

```js
const audio = { ctx: new AudioContext(), buffers: new Map() };
audio.master = audio.ctx.createGain();
audio.master.connect(audio.ctx.destination);

function unlockAudio() {
  if (audio.ctx.state === 'running') return;
  audio.ctx.resume().then(() => {
    for (const t of ['pointerdown', 'keydown']) removeEventListener(t, unlockAudio, true);
  });
}
for (const t of ['pointerdown', 'keydown']) addEventListener(t, unlockAudio, true);

async function loadSound(name, url) {
  const data = await (await fetch(url)).arrayBuffer();
  audio.buffers.set(name, await audio.ctx.decodeAudioData(data));
}
function playSound(name, { volume = 1, rate = 1 } = {}) {
  const buf = audio.buffers.get(name);
  if (!buf || audio.ctx.state !== 'running') return;   // silently skip until unlocked
  const src = audio.ctx.createBufferSource();
  const gain = audio.ctx.createGain();
  src.buffer = buf; src.playbackRate.value = rate; gain.gain.value = volume;
  src.connect(gain).connect(audio.master);
  src.start();
}
```

Use short `.ogg`/`.m4a` or `.mp3` for effects (`decodeAudioData` handles all in current browsers; `.mp3` is the safe
common choice for Safari). For long music, use an `<audio>` element routed through
`audio.ctx.createMediaElementSource(el)` so it streams instead of decoding minutes of PCM into memory.

### 7. Loading before starting

Load images with `img.decode()` so the first frame does not stutter while decoding:

```js
async function loadImage(url) { const img = new Image(); img.src = url; await img.decode(); return img; }
const [hero] = await Promise.all([loadImage('assets/hero.png'), loadSound('jump', 'assets/jump.mp3')]);
```

A complete single-file starter that combines all of the above is in
[references/canvas-template.md](references/canvas-template.md).

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Game runs 2.4x faster on a 144 Hz monitor | Moving by a fixed amount per rAF call | Fixed-step loop; move by `speed * dt` inside `update` |
| Everything blurry on phones/retina | Canvas backing store at CSS size, stretched by DPR | Size `canvas.width/height` in device pixels (step 2) |
| Pixel art blurry after resize | Setting `canvas.width` resets `imageSmoothingEnabled` to true | Set it again inside `resize()` |
| Shimmering/uneven pixels while scrolling | Non-integer scale or drawing at fractional positions | Integer `scale`; `Math.round` positions in the back buffer |
| Player teleports/spirals after switching tabs | Huge `dt` on return fed into the accumulator | Clamp `dt` (`MAX_FRAME`) and reset `last` on `visibilitychange` |
| Key stays held after alt-tab | `keyup` fired while window unfocused | Clear input on `blur` and on hide |
| Holding a key spams jumps | Using `keydown` repeats as presses | Ignore `e.repeat` for `pressed` |
| Arrow keys scroll the page | Default browser action | `preventDefault()` for game keys only |
| Touch drag scrolls/zooms the page | Default touch behaviour | `touch-action: none` on the canvas |
| `navigator.getGamepads()` always empty | No button pressed yet, or insecure context | Ask player to press a button; serve over HTTPS/localhost |
| Pad values never change in Chrome | Cached a `Gamepad` object | Call `getGamepads()` every frame |
| No sound, console says AudioContext not allowed to start | Context never resumed in a gesture | `resume()` in the first `pointerdown`/`keydown` |
| Sound plays on desktop, silent on iPhone | Ring/silent switch mutes Web Audio on iOS | Tell players; where `navigator.audioSession` exists (WebKit only), set its `type = 'playback'` before resuming |
| Assets fail to load from `file://` | `fetch` blocked on file URLs | Run a static server (`npx vite`, `python3 -m http.server`) |

## Done when

- [ ] Movement speed is identical at 60 Hz and 120+ Hz (test with a high-refresh display or DevTools rendering
      "frame rate" throttling).
- [ ] Pixel art is sharp at several window sizes and at browser zoom 100/150/200%; no blur, no uneven pixel widths.
- [ ] Hiding the tab for 30 s and returning resumes cleanly with no jump and no stuck keys.
- [ ] First click/tap/keypress unlocks audio; no "AudioContext was not allowed to start" error after that.
- [ ] Keyboard, mouse/touch and a gamepad (if supported by the game) all drive the same actions.
- [ ] Arrow keys and touch drags do not scroll the page.
- [ ] Console is free of errors; the game is served over a static server, not `file://`.
