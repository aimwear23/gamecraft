---
name: game-loop-and-timing
description: Build a game loop that behaves the same at 30, 60 or 240 fps - fixed timestep with an accumulator, render interpolation, frame-rate independent smoothing, pause and slow motion, deterministic replays. Use when physics "feels different on my friend's PC", movement speeds up on high refresh monitors, lerp smoothing is jittery, you need a pause menu or bullet time, or you want replays or lockstep that stay in sync.
---

# Game loop and timing

Most timing bugs come from one mistake: letting the simulation step size follow the frame rate. The fix is to
run gameplay and physics in fixed steps fed by an accumulator, draw whatever falls between two steps by
interpolating, and treat "time" as a value you own (scaled, pausable, recordable) rather than something you read
from the clock wherever you like.

## Check first

- Engine-neutral. Engine notes were checked against Godot 4.4, Unity 6, Unreal 5.5, Phaser 3.80, Bevy 0.15+.
  On older versions the ideas hold; look up the current name of each setting before writing it.
- Does the engine already own the loop? Godot, Unity, Unreal, Bevy and Phaser do: use their fixed-step callback
  instead of writing your own accumulator. A hand-rolled loop belongs only in custom engines, plain canvas,
  pygame-ce and LÖVE.
- Find where movement happens now. `grep` for the frame callback (`_process`, `Update`, `Tick`, `update(`) and
  list what moves objects there. Physics bodies moved from the variable-step callback are the usual culprit.
- Ask whether the game needs replays, rollback or lockstep netcode. If yes, determinism rules (step 6) apply
  from day one; retrofitting them is expensive.
- Load the engine skill next for exact APIs: `godot-*`, `unity-*`, `unreal-*`, `phaser-*`, `canvas-game-loop`,
  `bevy-ecs`, `pygame-ce` or `love2d`.

## Playbook

### 1. Split the frame into "simulate" and "present"

| Runs at a fixed rate (simulate) | Runs once per rendered frame (present) |
|---|---|
| Physics, collisions, movement, AI decisions, cooldowns, anything that changes game state | Rendering, interpolation, camera smoothing, UI animation, particles that do not affect gameplay |
| Reads input that was sampled and buffered | Samples input and stores it for the next step |

Rule: if the value can change who wins, it lives in the simulate column.

### 2. Fixed timestep with an accumulator

TypeScript, for a loop you own (canvas, custom engine). Starting values: 60 Hz step, at most 5 steps per frame.

```ts
const STEP = 1 / 60;          // seconds per simulation step (starting value: 60 Hz)
const MAX_FRAME = 0.25;       // clamp long frames (tab switch, debugger) so we don't spiral
let accumulator = 0;
let last = performance.now() / 1000;

function frame(nowMs: number) {
  const now = nowMs / 1000;
  let frameTime = now - last;
  last = now;
  if (frameTime > MAX_FRAME) frameTime = MAX_FRAME;

  accumulator += frameTime * clock.scale;   // clock.scale: 1 normal, 0.3 slow-mo, 0 paused
  let steps = 0;
  while (accumulator >= STEP && steps < 5) {
    previousState.copyFrom(currentState);   // keep last state for interpolation
    simulate(currentState, STEP);           // always the same dt
    accumulator -= STEP;
    steps++;
  }
  if (steps === 5) accumulator = 0;         // still behind: drop time instead of freezing

  const alpha = accumulator / STEP;         // 0..1, how far we are toward the next step
  render(previousState, currentState, alpha);
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
```

Why each piece exists:
- `MAX_FRAME` and the step cap stop the "spiral of death": a slow frame causes more steps, which make the next
  frame slower.
- Copying the previous state is what makes interpolation possible; without it high refresh screens still show
  60 Hz judder.
- Scaling the accumulator, not `STEP`, gives slow motion without changing physics behaviour.

### 3. Interpolate when rendering

```ts
function render(prev: State, curr: State, alpha: number) {
  for (const e of curr.entities) {
    const p = prev.get(e.id) ?? e;                 // newly spawned: no previous, draw as is
    const x = p.x + (e.x - p.x) * alpha;
    const y = p.y + (e.y - p.y) * alpha;
    const angle = lerpAngle(p.angle, e.angle, alpha);
    drawSprite(e.sprite, x, y, angle);
  }
}

function lerpAngle(a: number, b: number, t: number) {
  let d = (b - a) % (Math.PI * 2);
  if (d > Math.PI) d -= Math.PI * 2;
  if (d < -Math.PI) d += Math.PI * 2;
  return a + d * t;                                 // shortest way round
}
```

Teleports (respawn, portal) must set `prev = curr` for that entity, or it streaks across the screen for one
frame. Give entities a `teleported` flag that the step sets and the renderer honours.

Interpolation draws up to one step in the past (16.7 ms at 60 Hz). That is normally invisible. If a twitch
game needs less, raise the step rate (120 Hz) rather than extrapolating, which overshoots on collisions.

### 4. Variable delta time: the rules when you must use it

Some things stay in the per-frame callback (camera, UI, cosmetic effects). Then:

- Multiply every rate by `dt`: `pos += vel * dt`, `vel += accel * dt`. A per-frame constant (`pos += 5`) runs
  4x faster at 240 fps.
- Semi-implicit Euler (update velocity first, then position with the new velocity) is stable enough for games;
  plain Euler drifts. Projectile arcs still vary slightly with frame rate; put anything gameplay-relevant in the
  fixed step.
- Timers count down by `dt` and carry the remainder: `t -= dt; while (t <= 0) { fire(); t += interval; }`.
  Resetting to `interval` loses time and fires slower on low fps.
- Never compare float time for equality. Use `>=`.

### 5. Frame-rate independent smoothing (the lerp trap)

`x = lerp(x, target, 0.1)` every frame converges twice as fast at 120 fps as at 60 fps. Use exponential decay:

```ts
// k: how fast to close the gap, in 1/seconds. Starting value 10 (about 63% of the gap closed every 0.1 s).
function damp(current: number, target: number, k: number, dt: number) {
  return target + (current - target) * Math.exp(-k * dt);
}
// Equivalent form if your engine has lerp:  lerp(current, target, 1 - exp(-k * dt))

// From a half-life (time to close half the gap), which designers find easier to tune:
const kFromHalfLife = (halfLife: number) => Math.LN2 / halfLife;
```

Use it for camera follow, UI value tweens, aim smoothing. For vectors apply it per component, for rotations use
slerp with the same `1 - exp(-k*dt)` factor. If you need overshoot or to stop exactly, use a critically damped
spring (`SmoothDamp` in Unity) instead.

### 6. Pause and time scale

Own one clock object and read time only through it.

```ts
class GameClock {
  scale = 1;            // 0 = paused, 0.25 = bullet time, 2 = fast-forward
  simTime = 0;          // advances only with simulation steps
  tick = 0;             // integer step counter: the real timeline for replays and netcode
  advance(step: number) { this.simTime += step; this.tick++; }
}
```

- Pause = `scale = 0`. Menus, UI animation and the pause screen itself run on unscaled real time.
- Separate clocks for separate things if needed: a world clock that slows in bullet time and a player clock
  that slows less.
- Audio: pitch-shift or duck on slow-mo explicitly; most engines do not tie audio to time scale.
- Do not change `STEP` for slow motion. Scaling the accumulator keeps physics identical at every speed. Very low
  scales (0.05) then produce visibly stepped motion: interpolation hides it.
- Hit-stop (freeze for 3-6 frames on impact): set scale to 0 and count down a real-time timer to restore it.

### 7. Deterministic simulation for replays and lockstep

A replay that stores only inputs works only if the same inputs always produce the same states.

1. Step on a fixed tick; record `(tick, input)` pairs, not timestamps.
2. One seeded RNG for gameplay, advanced only inside the simulation. Cosmetic randomness gets its own RNG.
   (See `procedural-generation` for RNG discipline.)
3. No reading wall-clock time, frame count, or `dt` inside the step.
4. Iterate entities in a stable order (by id), never by hash map or set order.
5. Floats: same binary and same platform is usually deterministic; across CPUs, compilers or browsers it is not
   guaranteed (fused multiply-add, `Math.sin` implementations). For cross-platform lockstep use fixed-point
   integers for positions and velocities.
6. Engine physics engines are generally not deterministic across machines. Lockstep and rollback games keep
   their own simple physics or use a deterministic library.
7. Verify: every N ticks hash the state (positions as integers, health, RNG state) and compare a live run with
   a replay run. The first tick where hashes differ points at the bug.

```python
import hashlib, struct
def state_hash(entities, rng_state) -> str:
    h = hashlib.sha256()
    for e in sorted(entities, key=lambda e: e.id):
        h.update(struct.pack("<iiii", e.id, e.x_fixed, e.y_fixed, e.hp))
    h.update(repr(rng_state).encode())
    return h.hexdigest()[:16]
```

### 8. Engine mapping

| Engine | Fixed step | Interpolation | Time scale / pause |
|---|---|---|---|
| Godot 4 | `_physics_process(delta)`, rate in Project Settings > Physics > Common > Physics Ticks Per Second (default 60) | Project Settings `physics/common/physics_interpolation` (2D in 4.3, 3D in 4.4); for custom drawing use `Engine.get_physics_interpolation_fraction()` | `Engine.time_scale`; `get_tree().paused = true` with `process_mode = PROCESS_MODE_ALWAYS` on pause menus |
| Unity | `FixedUpdate`, `Time.fixedDeltaTime` (default 0.02 = 50 Hz) | `Rigidbody.interpolation = Interpolate` per body | `Time.timeScale`; UI uses `Time.unscaledDeltaTime`; `Time.maximumDeltaTime` caps catch-up |
| Unreal 5 | Ticks are variable; enable Physics Substepping or Async Physics Tick (Chaos) for fixed physics | Handled by physics smoothing settings | `UGameplayStatics::SetGlobalTimeDilation`, `SetGamePaused`; actors that must run while paused call `SetTickableWhenPaused(true)` |
| Bevy | `FixedUpdate` schedule, `Time<Fixed>` (default 64 Hz); change with `Time::<Fixed>::from_hz(60.0)` resource | Read `Time<Fixed>::overstep_fraction()` in `Update` and blend transforms | `Time<Virtual>`: `pause()`, `set_relative_speed(0.5)` |
| Phaser 3 | Arcade Physics steps at its world `fps` setting (default 60) | Not built in for sprites; interpolate manually for custom sims | `this.physics.world.timeScale` (note: higher = slower), `this.scene.pause()`, `this.time.timeScale` |
| pygame-ce / LÖVE / canvas | Write the accumulator loop above | Write it | Your own clock object |

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Game runs faster on 144 Hz monitors | Per-frame constants, or vsync-locked logic with no `dt` | Move gameplay to the fixed step; multiply remaining rates by `dt` |
| Objects stutter on high refresh screens even though physics is fixed | No render interpolation | Interpolate between previous and current state with `alpha` |
| Character jitters against the camera | Camera follows in fixed step, sprite interpolated (or the reverse) | Update the camera in the present phase from the interpolated target position |
| Game freezes for seconds after alt-tab | Huge `frameTime` drives hundreds of catch-up steps | Clamp frame time (0.25 s) and cap steps per frame |
| Smoothing feels different on every machine | `lerp(a, b, constant)` per frame | `1 - exp(-k*dt)` factor |
| Jump height varies with fps | Gravity integrated in variable step | Integrate in the fixed step |
| Input missed (jump press lost) | Input read inside fixed step that ran 0 times this frame | Latch presses each frame; consume them in the next step |
| Replay desyncs after a minute | Unordered iteration, unseeded RNG, `dt` or wall clock in logic | Apply step 7 checklist; compare per-tick state hashes |
| Pause menu animations frozen | UI uses scaled time | Unscaled time for UI; `PROCESS_MODE_ALWAYS` in Godot |
| Physics explodes in slow motion | `STEP` shrunk with time scale | Keep `STEP` fixed, scale the accumulator |

## Done when

- [ ] All gameplay state changes happen in the fixed step; `grep` shows no movement of physics bodies in the
      per-frame callback.
- [ ] Capping the frame rate to 30 and uncapping to 240+ gives the same jump height, run speed and timer lengths
      (measure one of each).
- [ ] Rendering interpolates (or the engine's interpolation is on) and teleports do not streak.
- [ ] Every smoothing call uses an exponential-decay factor, not a constant lerp.
- [ ] Pause stops gameplay while menus still animate; slow motion leaves physics behaviour unchanged.
- [ ] If replays or lockstep are planned: a recorded run replays with matching state hashes for at least
      10 minutes of play.
