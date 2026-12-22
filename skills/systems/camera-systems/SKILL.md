---
name: camera-systems
description: Builds game cameras that feel smooth and never jitter - 2D follow with deadzone and look-ahead, frame-rate independent smoothing, room and level bounds, pixel-perfect snapping, third-person orbit with wall collision, trauma-based screen shake and split-screen. Use when the user says "camera follow", "camera is jittery", "smooth camera", "camera lag", "keep camera inside the level", "room transitions", "pixel perfect camera", "third person camera goes through walls", "orbit camera", "screen shake" or "split screen".
---

# Camera systems

A good camera is a few small, separate layers: follow target, smoothing, look-ahead, bounds, then shake on top,
then snapping last. Build them as separate steps in one update function, in that order, and every "feel" problem
becomes one number to tune instead of a tangle.

## Check first

- **2D or 3D, and what already exists.** Godot `Camera2D`/`Camera3D` + `SpringArm3D`; Unity Cinemachine (this
  skill names Cinemachine 3.x components; 2.x uses `CinemachineVirtualCamera` and different component names);
  Unreal `USpringArmComponent` + `UCameraComponent` and `APlayerCameraManager`; web: your own transform. Prefer the
  engine's camera tools when they cover the need (engine notes at the end).
- **How the target moves.** If it moves in a fixed physics step and renders at a different rate, the camera must
  follow the *interpolated* position or it will jitter. Check whether physics interpolation is on (see
  `game-loop-and-timing`).
- **Pixel art?** Then read step 5 and load `pixel-art-pipeline`.
- **The game's numbers.** View size, tile size, how fast the player moves. Values below are starting values.

## Playbook

### 1. One camera update, in a fixed order, after the target moves

```ts
function updateCamera(cam: Cam, target: Target, dt: number) {
  const goal = followGoal(cam, target);      // 2: where we want to be (deadzone + look-ahead)
  cam.pos = smoothTo(cam.pos, goal, cam.followRate, dt); // 3: frame-rate independent smoothing
  cam.pos = clampToBounds(cam.pos, cam.view, cam.room);  // 4: never show outside the level
  const shake = shakeOffset(cam, dt);        // 7: added on top, never fed back into cam.pos
  cam.renderPos = snap(add(cam.pos, shake), cam.pixelSnap); // 5: only the rendered value is snapped
}
```

Run it after gameplay has moved the target for this frame (Unity `LateUpdate`, Godot `process_priority` on the
camera higher than the player, Unreal camera manager / tick group `TG_PostUpdateWork`).

### 2. Follow goal: deadzone window and look-ahead

```ts
// Deadzone: the camera only moves when the target leaves a box around the camera centre.
const DEADZONE = { w: 48, h: 32 };       // world units; starting value about 1/8 of the view
const LOOK_AHEAD = 64;                   // how far to lead in the facing/velocity direction
const LOOK_RATE = 3;                     // how fast the lead swings when the player turns (per second)

function followGoal(cam: Cam, t: Target) {
  let gx = cam.pos.x, gy = cam.pos.y;
  const dx = t.x - cam.pos.x, dy = t.y - cam.pos.y;
  if (Math.abs(dx) > DEADZONE.w / 2) gx = t.x - Math.sign(dx) * DEADZONE.w / 2;
  if (Math.abs(dy) > DEADZONE.h / 2) gy = t.y - Math.sign(dy) * DEADZONE.h / 2;
  // Smooth the lead itself, or turning around makes the camera lurch.
  const wanted = Math.abs(t.vx) > 1 ? Math.sign(t.vx) * LOOK_AHEAD : cam.lead;
  cam.lead = expDecay(cam.lead, wanted, LOOK_RATE, cam.dt);
  return { x: gx + cam.lead, y: gy };
}
```

- Platformers: follow vertically only when the player lands on a new height (lock Y to the last grounded height,
  but follow immediately if the player falls below the view or climbs above a top band). Jumping then does not bob
  the whole screen.
- Top-down: lead toward the aim direction (mouse or right stick), capped at about 20% of the view.

### 3. Smoothing that does not depend on frame rate

`pos = lerp(pos, goal, 0.1)` moves 10% *per frame*: twice as fast at 120 fps as at 60 fps. Use exponential decay:

```ts
// rate: how quickly the gap closes, per second. Starting values: 4 (lazy) to 12 (tight).
function expDecay(a: number, b: number, rate: number, dt: number) {
  return b + (a - b) * Math.exp(-rate * dt);
}
function smoothTo(p: Vec2, g: Vec2, rate: number, dt: number): Vec2 {
  return { x: expDecay(p.x, g.x, rate, dt), y: expDecay(p.y, g.y, rate, dt) };
}
// Prefer thinking in half-life? rate = Math.LN2 / halfLifeSeconds (half-life 0.08 s -> rate ~8.7).
```

Smoothing always lags; that is what look-ahead is for. If the target teleports (respawn, door), set `cam.pos`
directly instead of smoothing across the map.

### 4. Bounds and rooms

```ts
function clampAxis(c: number, half: number, min: number, max: number) {
  if (max - min <= half * 2) return (min + max) / 2;  // room smaller than the view: centre it
  return Math.min(Math.max(c, min + half), max - half);
}
function clampToBounds(p: Vec2, view: Size, r: Rect): Vec2 {
  return { x: clampAxis(p.x, view.w / 2, r.x, r.x + r.w), y: clampAxis(p.y, view.h / 2, r.y, r.y + r.h) };
}
```

- Clamp **after** smoothing so the camera cannot overshoot a wall. Clamp the goal too if you see it "lean"
  against the edge and then catch up when the player turns.
- Zoom changes the half-size; recompute the clamp with the current zoom.
- Room-by-room games: on room change, freeze player input, tween the camera from the old clamped position to the
  new clamped position over 0.3-0.5 s with an ease-in-out, then switch the bounds and unfreeze.

### 5. Pixel-perfect cameras

- Render the world at the game's native resolution and scale up by a whole number (see `pixel-art-pipeline`).
- Keep `cam.pos` as a float. Snap only the rendered position: `Math.round(x * ppu) / ppu` where `ppu` is pixels per
  world unit (1 if the world is in pixels).
- Snap sprites to the same grid, or a sprite moving at 0.5 px per frame will shimmer against the background.
- Smoothing makes low-res cameras crawl one pixel at a time near the goal; that is expected. If it looks steppy,
  raise the follow rate rather than removing the snap.
- Optional smoothness trick: render the low-res world one pixel larger than the view, then offset the final upscaled
  image by the fractional remainder in screen pixels. Smooth scrolling, still crisp pixels.

### 6. Third-person orbit with collision

```ts
// Starting values: distance 4 m, pitch -70..+60 degrees, probe radius 0.25 m.
let yaw = 0, pitch = -15, dist = 4, currentDist = 4;

function orbit(look: Vec2, dt: number, pivot: Vec3): { pos: Vec3; lookAt: Vec3 } {
  yaw += look.x * SENS_X * dt;                       // stick: * dt; mouse delta: no dt
  pitch = clamp(pitch - look.y * SENS_Y * dt, -70, 60);
  const dir = fromYawPitch(yaw, pitch);              // unit vector from pivot toward the camera
  // Sphere-cast from the pivot (shoulder height, not the feet) toward the desired spot.
  const hit = sphereCast(pivot, dir, dist, 0.25, { ignore: player });
  const wanted = hit ? Math.max(hit.distance - 0.1, 0.5) : dist;
  // Pull in instantly (never show the inside of a wall), ease back out slowly.
  currentDist = wanted < currentDist ? wanted : expDecay(currentDist, wanted, 4, dt);
  return { pos: add(pivot, scale(dir, currentDist)), lookAt: pivot };
}
```

- Use a sphere (or box) cast, not a ray: a ray lets the near clip plane slice into the wall.
- Put the pivot over the shoulder (offset right 0.5 m) for shooters so the crosshair is not blocked by the head.
- When the camera gets very close, fade the character out instead of clipping into it.
- Thin props (fences, foliage) should be on a layer the camera ignores, or the camera twitches past every post.

### 7. Screen shake from trauma

Random offsets every frame look like noise, and stacking shakes from several hits blows up. Keep one `trauma`
value from 0 to 1, add to it on events, decay it, and derive the shake from it:

```ts
let trauma = 0;
const MAX_OFFSET = 12;      // pixels (2D) or ~0.3 m (3D); starting value
const MAX_ANGLE = 3;        // degrees of roll; 0 for pixel art
const DECAY = 1.2;          // trauma lost per second
const FREQ = 18;            // noise speed

function addTrauma(amount: number) { trauma = Math.min(1, trauma + amount); } // hit 0.2, explosion 0.5

function shakeOffset(cam: Cam, dt: number) {
  trauma = Math.max(0, trauma - DECAY * dt);
  const s = trauma * trauma * settings.shakeScale;    // squared: small hits stay subtle
  const t = cam.time * FREQ;
  return {
    x: MAX_OFFSET * s * noise1(t, 0),                  // smooth noise in -1..1, different seed per axis
    y: MAX_OFFSET * s * noise1(t, 100),
    angle: MAX_ANGLE * s * noise1(t, 200),
  };
}
```

- `noise1` can be Perlin/simplex, or the sum of two sines at unrelated frequencies if no noise function is handy.
- Apply shake to the rendered camera only (a child transform or offset), never to the follow position.
- `settings.shakeScale` comes from the accessibility/reduce-motion setting (0 to 1). See `game-juice` and
  `game-accessibility`.

### 8. Split-screen

- One camera per player, each with a viewport rectangle. Two players on a wide screen: side by side (vertical
  split) keeps each view's aspect close to 8:9; top/bottom keeps horizontal vision. Pick by genre, or let players
  choose.
- Three players: use a 2x2 grid with a map, scoreboard or the shared camera in the fourth cell.
- Each viewport gets its own HUD, scaled to the viewport size, inside its own safe margins.
- One audio listener only: place it at the average player position, or at player 1 with other players' sounds
  panned by screen region.
- Shared-camera alternative: frame all players (centre on their bounding box, zoom out to fit) up to a maximum zoom,
  then split. Dynamic split lines are extra work; only build one if the game is about players drifting apart.

## Engine notes

- **Godot 4.** `Camera2D` has `position_smoothing_enabled`/`position_smoothing_speed` (exponential),
  `drag_horizontal_enabled`/`drag_vertical_enabled` with drag margins (the deadzone), `limit_left/right/top/bottom`
  (bounds) and `offset` (use for shake). 3D: `SpringArm3D` (`spring_length`, `collision_mask`, a `shape` for sphere
  casting, `add_excluded_object(player_rid)`) with a `Camera3D` child. Split-screen: `SubViewportContainer` +
  `SubViewport` per player with its own camera; in 2D set `sub_viewport.world_2d = get_viewport().world_2d` so all
  views share one world. Load `godot-ui` for viewport layout.
- **Unity (Cinemachine 3.x).** `CinemachineCamera` + `CinemachinePositionComposer` (dead zone, lookahead, damping)
  for 2D; `CinemachineConfiner2D` for bounds; `CinemachineOrbitalFollow` + `CinemachineRotationComposer` for orbit;
  `CinemachineDeoccluder` for wall collision; `CinemachineImpulseSource`/`CinemachineImpulseListener` for shake;
  URP's Pixel Perfect Camera plus the `CinemachinePixelPerfect` extension. Split-screen: one Unity `Camera` per
  player with `Camera.rect`, and Cinemachine output channels so each brain only sees its own cameras.
- **Unreal 5.** `USpringArmComponent`: `TargetArmLength`, `bDoCollisionTest`, `ProbeSize`, `ProbeChannel`,
  `bUsePawnControlRotation`, `bEnableCameraLag` + `CameraLagSpeed` (smoothing). Shake: a `UCameraShakeBase` asset
  with a Perlin noise pattern, played with `PlayerCameraManager->StartCameraShake(ShakeClass, Scale)`; pass the
  reduce-motion scale as `Scale`. Split-screen: Project Settings > Maps & Modes > Local Multiplayer.
- **Web / canvas.** `ctx.setTransform(z, 0, 0, z, Math.round(view.w / 2 - cam.x * z), Math.round(view.h / 2 -
  cam.y * z))` with `ctx.imageSmoothingEnabled = false` for pixel art. Load `canvas-game-loop`.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Player jitters while the background is smooth (or the reverse) | Camera follows the physics position, not the interpolated one, or updates before the player | Follow the interpolated transform; update the camera last |
| Camera feels different at 144 Hz | `lerp(a, b, constant)` per frame | `expDecay` with `dt` |
| Camera snaps sideways when the player turns | Look-ahead changes instantly | Smooth the lead value separately |
| Screen bobs on every jump | Vertical follow with no platform lock | Follow Y on landing, or outside a vertical band |
| Edge of the map visible | Clamping before smoothing, or clamp ignores zoom | Clamp last, using current zoom |
| Pixel art shimmers when scrolling | Camera or sprites at fractional pixels | Snap the rendered camera and sprites to the pixel grid |
| Third-person camera sees through walls | Raycast instead of sphere cast, or slow pull-in | Sphere cast with near-plane-sized radius; pull in instantly |
| Shake keeps drifting the camera off target | Shake added to the follow position | Add shake to a render-only offset |
| Several explosions make an unreadable shake | Shakes added independently | One trauma value, clamped to 1, squared |

## Done when

- [ ] Camera movement looks the same at 30, 60 and 144 fps (cap the frame rate to check).
- [ ] No jitter of the player against the background while running and jumping.
- [ ] The camera never shows outside the level bounds, including while zoomed and while shaking (or shake is
      allowed past bounds on purpose).
- [ ] Teleports and room changes do not smear the camera across the map.
- [ ] Pixel art stays crisp with no shimmer while scrolling (if pixel art).
- [ ] Third-person camera never shows the inside of geometry when backed into a corner (if 3D).
- [ ] Screen shake uses one trauma value and respects the shake/reduce-motion setting, including 0.
- [ ] Each split-screen view has its own HUD inside safe margins (if split-screen).
