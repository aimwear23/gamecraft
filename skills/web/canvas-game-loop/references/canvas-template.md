# Single-file canvas starter

Everything from the canvas-game-loop playbook in one runnable page: fixed-step loop with interpolation, integer
pixel scaling with devicePixelRatio, keyboard/pointer/gamepad input, pause on hide, and audio unlock. The game
content is a sample (a square that moves with arrows/WASD/stick or follows a held pointer, and beeps on Space,
pad A or tap); replace it with the user's game.

Save as `index.html` and serve it with any static server (`npx vite`, `python3 -m http.server`); do not open it
from `file://`.

```html
<!doctype html>
<!--
  Single-file canvas starter: fixed-step loop, integer pixel scaling, keyboard/pointer/gamepad input,
  pause on hide, audio unlock. Sample content only: a square you move with arrows/WASD/stick/tap.
  Serve with a static server (e.g. `npx vite` or `python3 -m http.server`) and open in a browser.
-->
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>Canvas starter</title>
  <style>
    html, body { margin: 0; height: 100%; background: #000; overflow: hidden; }
    canvas { display: block; width: 100vw; height: 100dvh; touch-action: none; image-rendering: pixelated; }
  </style>
</head>
<body>
<canvas id="game" tabindex="0"></canvas>
<script type="module">
// ---------- config (starting values) ----------
const VIEW_W = 320, VIEW_H = 180;
const STEP = 1 / 60;
const MAX_FRAME = 0.25;
const DEADZONE = 0.2;
const SPEED = 90; // logical px per second (sample value)

// ---------- canvas + scaling ----------
const canvas = document.getElementById('game');
const ctx = canvas.getContext('2d', { alpha: false });
const view = new OffscreenCanvas(VIEW_W, VIEW_H);
const vctx = view.getContext('2d');
let scale = 1, offX = 0, offY = 0;

function resize(w, h) {
  canvas.width = Math.max(1, w);
  canvas.height = Math.max(1, h);
  ctx.imageSmoothingEnabled = false;
  scale = Math.max(1, Math.floor(Math.min(canvas.width / VIEW_W, canvas.height / VIEW_H)));
  offX = Math.floor((canvas.width - VIEW_W * scale) / 2);
  offY = Math.floor((canvas.height - VIEW_H * scale) / 2);
}
const ro = new ResizeObserver(([entry]) => {
  const box = entry.devicePixelContentBoxSize?.[0];
  resize(box ? box.inlineSize : Math.round(entry.contentRect.width * devicePixelRatio),
         box ? box.blockSize : Math.round(entry.contentRect.height * devicePixelRatio));
});
try { ro.observe(canvas, { box: 'device-pixel-content-box' }); } catch { ro.observe(canvas); }
function watchDpr() {
  matchMedia(`(resolution: ${devicePixelRatio}dppx)`).addEventListener('change', () => {
    const r = canvas.getBoundingClientRect();
    resize(Math.round(r.width * devicePixelRatio), Math.round(r.height * devicePixelRatio));
    watchDpr();
  }, { once: true });
}
watchDpr();

// ---------- input ----------
const GAME_KEYS = new Set(['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space', 'KeyW', 'KeyA', 'KeyS', 'KeyD']);
const input = {
  down: new Set(), pressed: new Set(),
  pointer: { x: 0, y: 0, down: false, pressed: false },
  pad: null, padPrev: [], padPressed: new Set(),
  isDown(c) { return this.down.has(c); },
  wasPressed(c) { return this.pressed.has(c); },
  endStep() { this.pressed.clear(); this.padPressed.clear(); this.pointer.pressed = false; },
  clear() { this.down.clear(); this.pressed.clear(); this.padPressed.clear(); this.pointer.down = false; },
  pollGamepads() {
    this.pad = navigator.getGamepads?.().find(p => p && p.connected) ?? null;
    if (!this.pad) return;
    this.pad.buttons.forEach((b, i) => {
      if (b.pressed && !this.padPrev[i]) this.padPressed.add(i);
      this.padPrev[i] = b.pressed;
    });
  },
};
addEventListener('keydown', e => {
  if (GAME_KEYS.has(e.code)) e.preventDefault();
  if (!e.repeat) input.pressed.add(e.code);
  input.down.add(e.code);
});
addEventListener('keyup', e => input.down.delete(e.code));
addEventListener('blur', () => input.clear());

function toLogical(e) {
  const r = canvas.getBoundingClientRect();
  const dx = (e.clientX - r.left) * (canvas.width / r.width);
  const dy = (e.clientY - r.top) * (canvas.height / r.height);
  return { x: (dx - offX) / scale, y: (dy - offY) / scale };
}
canvas.addEventListener('pointerdown', e => {
  canvas.setPointerCapture(e.pointerId);
  Object.assign(input.pointer, toLogical(e), { down: true, pressed: true });
});
canvas.addEventListener('pointermove', e => Object.assign(input.pointer, toLogical(e)));
canvas.addEventListener('pointerup', () => { input.pointer.down = false; });
canvas.addEventListener('pointercancel', () => { input.pointer.down = false; });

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
    if (p.buttons[12]?.pressed) y -= 1;
    if (p.buttons[13]?.pressed) y += 1;
    if (p.buttons[14]?.pressed) x -= 1;
    if (p.buttons[15]?.pressed) x += 1;
  }
  const len = Math.hypot(x, y);
  return len > 1 ? { x: x / len, y: y / len } : { x, y };
}

// ---------- audio ----------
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

function beep(freq = 440, dur = 0.08) { // synthesized so the template needs no asset files
  if (audio.ctx.state !== 'running') return;
  const osc = audio.ctx.createOscillator();
  const gain = audio.ctx.createGain();
  osc.frequency.value = freq;
  gain.gain.setValueAtTime(0.2, audio.ctx.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, audio.ctx.currentTime + dur);
  osc.connect(gain).connect(audio.master);
  osc.start();
  osc.stop(audio.ctx.currentTime + dur);
}

// ---------- game state (sample) ----------
const player = { x: VIEW_W / 2, y: VIEW_H / 2, prevX: VIEW_W / 2, prevY: VIEW_H / 2, size: 8 };

function update(dt) {
  player.prevX = player.x; player.prevY = player.y;
  const m = moveAxis();
  player.x += m.x * SPEED * dt;
  player.y += m.y * SPEED * dt;
  if (input.pointer.down) { // move toward the finger/mouse
    const dx = input.pointer.x - player.x, dy = input.pointer.y - player.y, d = Math.hypot(dx, dy);
    if (d > 1) { player.x += (dx / d) * SPEED * dt; player.y += (dy / d) * SPEED * dt; }
  }
  player.x = Math.min(VIEW_W - player.size, Math.max(0, player.x));
  player.y = Math.min(VIEW_H - player.size, Math.max(0, player.y));
  if (input.wasPressed('Space') || input.padPressed.has(0) || input.pointer.pressed) beep(660);
}

function render(alpha) {
  vctx.fillStyle = '#1d2b53';
  vctx.fillRect(0, 0, VIEW_W, VIEW_H);
  const x = player.prevX + (player.x - player.prevX) * alpha;
  const y = player.prevY + (player.y - player.prevY) * alpha;
  vctx.fillStyle = '#ffec27';
  vctx.fillRect(Math.round(x), Math.round(y), player.size, player.size);
}

function present() {
  ctx.fillStyle = '#000';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(view, offX, offY, VIEW_W * scale, VIEW_H * scale);
}

// ---------- loop ----------
let last = 0, acc = 0, rafId = 0;
function frame(now) {
  rafId = requestAnimationFrame(frame);
  const dt = Math.min(MAX_FRAME, Math.max(0, (now - last) / 1000));
  last = now;
  acc += dt;
  input.pollGamepads();
  while (acc >= STEP) { update(STEP); input.endStep(); acc -= STEP; }
  render(acc / STEP);
  present();
}
function start() { last = performance.now(); acc = 0; rafId = requestAnimationFrame(frame); }
function stop() { cancelAnimationFrame(rafId); }

document.addEventListener('visibilitychange', () => {
  if (document.hidden) { stop(); input.clear(); audio.ctx.suspend(); }
  else { if (audio.ctx.state === 'suspended') audio.ctx.resume(); start(); }
});

canvas.focus();
start();
</script>
</body>
</html>
```
