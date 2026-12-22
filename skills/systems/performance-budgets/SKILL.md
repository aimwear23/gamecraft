---
name: performance-budgets
description: Sets frame-time budgets and finds what actually costs time - budget math for 60/120 fps, profiling on target hardware with each engine's tools, a CPU-bound vs GPU-bound test, draw calls and batching, overdraw, object pooling, garbage collection and allocations, LOD and culling, and mobile thermal limits. Use when the user says "my game is laggy", "low FPS", "stutter", "frame drops", "optimize my game", "too many draw calls", "GC spikes", "object pooling", "phone gets hot", "performance budget" or "is it CPU or GPU bound".
---

# Performance budgets

Performance work is budget accounting: decide how many milliseconds a frame may take, measure where they go on the
real target device, fix the biggest line item, measure again. Guessing and "optimising" code that the profiler
never flagged wastes days; a five-minute measurement usually points straight at the problem.

## Check first

- **Target devices and frame rate.** Which is the weakest device that must hit the target (old phone, Steam Deck,
  integrated GPU laptop, a 4-year-old console)? 30, 60, 120 fps? Ask; this defines every number below.
- **A repeatable test case.** A save or scene that reproduces the slow moment (the busiest fight, the biggest
  level) and a way to play it the same way each time.
- **Build type.** Profile development/release builds on the device. Editor numbers include editor overhead and
  debug checks; use them only to compare before and after on the same machine.
- **Engine version and profiler availability.** Tools named here: Godot 4.x, Unity 2022.3+/6, Unreal 5.x, Chromium
  DevTools. Names of panels change between versions; the measurements do not.

## Playbook

### 1. Do the budget math

```
budget_ms = 1000 / target_fps
30 fps -> 33.3 ms    60 fps -> 16.7 ms    90 fps (VR) -> 11.1 ms    120 fps -> 8.3 ms    144 fps -> 6.9 ms
```

Plan to use only 80-90% of it; the rest absorbs spikes, background OS work and future content. A sample split
for a 60 fps action game (starting values; the real split comes from measurement):

| System | Budget (ms) |
|---|---|
| Gameplay scripts | 2.5 |
| Physics | 2.0 |
| AI / pathfinding | 1.5 |
| Animation | 1.5 |
| Render submission (CPU) | 3.5 |
| UI | 1.0 |
| Audio | 0.5 |
| Headroom | 4.2 |
| **Total** | **16.7** |

The GPU has its own 16.7 ms running in parallel. Frame time is set by whichever side is slower.

Judge frames by percentiles, not averages: a 60 fps average with regular 50 ms spikes feels worse than a steady
45 fps.

```ts
const samples: number[] = [];
function recordFrame(ms: number) { samples.push(ms); if (samples.length > 600) samples.shift(); }
function report() {
  const s = [...samples].sort((a, b) => a - b);
  const pct = (p: number) => s[Math.min(s.length - 1, Math.floor(p * s.length))];
  return { median: pct(0.5), p95: pct(0.95), p99: pct(0.99), worst: s[s.length - 1] };
}
```

### 2. Measure first, with the engine's profiler

| Engine | Frame overview | Deep CPU | GPU | Draw calls / batching |
|---|---|---|---|---|
| Godot 4 | Debugger > Monitors (FPS, process/physics time) | Debugger > Profiler | Debugger > Visual Profiler | Monitors: draw calls, objects, primitives |
| Unity | Profiler window (CPU, GPU, Rendering, Memory modules); attach to a device build | Profiler timeline; Profile Analyzer to compare captures | GPU module; platform GPU tools | Frame Debugger; Rendering module stats |
| Unreal 5 | `stat unit` / `stat unitgraph` (Frame, Game, Draw, GPU) | Unreal Insights (`-trace=default`) | `stat gpu`, `ProfileGPU` | `stat scenerendering`, `stat rhi` |
| Web | DevTools Performance panel; `performance.mark/measure` | Performance panel flame chart | Performance panel GPU track | WebGL inspector extensions (count draw calls per frame) |

Rules:

- Capture the slow moment, not the menu. Record at least a few seconds so spikes appear.
- Look at the single biggest item first. Fixing a 0.2 ms function while a 9 ms one sits above it changes nothing.
- Turn V-Sync off (or note it) while measuring; with V-Sync on, frame time snaps to 16.7/33.3 ms and hides the real
  cost.
- Deep/instrumented profiling slows everything; use it to find *where*, then confirm the gain with normal profiling.
- Write the numbers down: test case, device, build, median/p99 before and after each change.

### 3. CPU-bound or GPU-bound?

1. Read CPU frame time (game + render threads) and GPU frame time from the profiler. The larger one is the limit.
2. Confirm with the resolution test: drop render resolution to 50% (render scale). Frame time falls a lot ->
   GPU-bound by pixels (fill rate, overdraw, heavy shaders, post effects). Barely changes -> CPU-bound, or
   GPU-bound by vertices/draw calls.
3. CPU-bound: is it gameplay code, physics, animation, or render submission (too many draw calls/objects)? The CPU
   profiler shows which.

Then go to the matching steps below. Fixing GPU cost in a CPU-bound game changes nothing.

### 4. Draw calls and batching (CPU render cost)

Each draw call has fixed CPU cost. Fewer, bigger draws are faster. Starting budgets: mobile 100-300 draw calls per
frame, desktop low thousands; measure your own target.

- Pack sprites and UI into atlases so they share one texture and material (see `sprite-sheets`).
- Same material on many objects -> batching works. Every unique material/texture/shader variant breaks a batch.
- Many identical meshes (grass, bullets, trees): GPU instancing. Godot `MultiMeshInstance2D/3D`; Unity GPU
  instancing on the material or the SRP Batcher in URP/HDRP; Unreal Instanced/Hierarchical Instanced Static Mesh
  components.
- Static level geometry: static batching (Unity), merged meshes, Unreal HLOD or Nanite for dense static meshes.
- UI: avoid rebuilding whole canvases when one number changes (Unity uGUI: split dynamic elements onto their own
  canvas).

### 5. Overdraw and fill rate (GPU pixel cost)

Overdraw is drawing the same pixel many times: stacked transparent particles, full-screen overlays, big
semi-transparent UI.

- Inspect with the overdraw view: Godot 3D viewport menu > Display Overdraw (or `Viewport.debug_draw` in code);
  Unity Scene view Overdraw draw mode, or the Rendering Debugger in URP; Unreal Optimization Viewmodes > Shader
  Complexity / Quad Overdraw.
- Fewer, smaller transparent particles; tight-fitting particle meshes instead of large quads with empty corners.
- Draw opaque objects front to back (engines do this); transparent objects cannot benefit, so keep them small.
- Full-screen post effects cost per pixel: lower resolution for blur/bloom, and offer quality settings.
- Mobile: resolution scaling (render at 70-80% and upscale) is often the biggest single win.

### 6. Object pooling

Spawning and destroying frequent objects (bullets, particles, damage numbers, enemies in waves) costs allocation,
initialisation and later garbage collection. Reuse them:

```ts
class Pool<T> {
  private free: T[] = [];
  constructor(private create: () => T, private reset: (o: T) => void, prewarm = 0) {
    for (let i = 0; i < prewarm; i++) this.free.push(create());   // prewarm during loading
  }
  get(): T { return this.free.pop() ?? this.create(); }
  release(o: T) { this.reset(o); this.free.push(o); }             // reset ALL state: timers, velocity, flags
}
const bullets = new Pool(() => new Bullet(), b => b.deactivate(), 200);
```

- Pool only what the profiler shows as churn. Pooling rare objects adds bugs for no gain.
- Released objects must stop processing, colliding and rendering (disable rather than move off-screen).
- Engine pools: Unity `UnityEngine.Pool.ObjectPool<T>`; Godot: keep nodes in the tree and toggle `visible`,
  `process_mode` and collision; Unreal: actor pools written per project (avoid frequent `SpawnActor` in hot paths).

### 7. Garbage collection and allocations

GC pauses show up as regular spikes. Target zero allocations per frame in steady gameplay.

- Unity C#: the Profiler's GC Alloc column shows per-frame allocations. Common sources in `Update`: string
  concatenation and formatting, LINQ, `foreach` over some collections in old runtimes, boxing value types, `new`
  arrays, closures/lambdas capturing variables, `GetComponent` in loops (cache it). Enable Incremental GC in Player
  Settings to spread pauses.
- Godot: GDScript uses reference counting, so spikes come less from GC and more from creating many objects/arrays
  per frame; reuse arrays and avoid per-frame `Dictionary` creation in hot loops. C# in Godot has the same GC rules
  as Unity C#.
- JavaScript: reuse vectors and arrays instead of creating `{x, y}` objects per entity per frame; avoid
  `array.map/filter` chains in the hot loop; check the Memory panel's allocation timeline.
- Update UI text only when the value changes, not every frame.

### 8. LOD, culling and update rates

- Engines frustum-cull by default; make sure huge single meshes are split so culling can work.
- Distance culling and LOD: Godot visibility ranges and automatic mesh LOD (3D); Unity `LODGroup`; Unreal static
  mesh LODs and HLOD. Starting value: switch LODs where the change is invisible at target resolution, not at fixed
  distances.
- Occlusion culling for indoor or dense scenes (Godot `OccluderInstance3D`, Unity Occlusion Culling bake, Unreal
  built-in occlusion queries).
- Do less work for things that are far or off-screen: tick AI at 10 Hz instead of every frame, animate off-screen
  characters at low rates or not at all. Godot `VisibleOnScreenNotifier2D/3D`; Unity `OnBecameVisible/Invisible`;
  Unreal tick intervals and significance manager.

### 9. Mobile and handheld thermal limits

Phones throttle when hot: a game that runs at 60 fps for 3 minutes may drop to 40 after 15.

- Test sustained play: 20-30 minutes on a mid-range device, plugged out, and track fps over time.
- Cap the frame rate (30 or 60) instead of running uncapped: Unity `Application.targetFrameRate`, Godot
  `Engine.max_fps`, Unreal `t.MaxFPS`, browsers follow display refresh via `requestAnimationFrame`.
- Leave 30%+ headroom on mobile; use dynamic resolution or quality steps when frame time rises.
- Read thermal state where the platform provides it (iOS thermal state notifications, Android thermal APIs, Unity
  Adaptive Performance on supported devices) and lower quality before the OS throttles.
- Battery: lower frame rate in menus and when paused.

### 10. The loop

1. Measure the test case on the target device; note median and p99.
2. Pick the biggest cost; form one hypothesis; change one thing.
3. Measure again the same way. Keep the change only if numbers improve; otherwise revert.
4. Repeat until inside budget with headroom, then add a quick perf check to the release checklist.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| "Optimised" for a day, no fps gain | Fixed code the profiler never flagged | Profile first; fix the biggest item |
| Smooth in editor, slow on device | Measured in editor on a fast PC | Profile a device build |
| Fps fine on average, game feels stuttery | Spikes (GC, loading, shader compile) | Track p99/worst frame; remove allocations; preload and warm shaders |
| Lowering resolution changed nothing | CPU-bound | Look at CPU profiler: scripts, physics, draw calls |
| Thousands of draw calls for a 2D game | Separate textures/materials per sprite | Atlases, shared materials, instancing |
| Particles tank the GPU on mobile | Overdraw from large transparent quads | Fewer/smaller particles, tight meshes, lower resolution |
| Pooled bullets keep hitting things | Released objects still collide | Disable collision and processing on release |
| Phone game slows after 15 minutes | Thermal throttling | Frame cap, headroom, sustained-play test |

## Done when

- [ ] Target device, frame rate and millisecond budget are written down.
- [ ] The heaviest test case was profiled on the target device, with median and p99 frame times recorded.
- [ ] It is known whether the game is CPU- or GPU-bound in that case, and the biggest cost was addressed first.
- [ ] Steady gameplay allocates close to nothing per frame (no regular GC spikes).
- [ ] p99 frame time sits inside the budget with headroom on the target device.
- [ ] Mobile: a 20-30 minute sustained-play test holds the target with a frame cap in place.
- [ ] Before/after numbers are recorded for each optimisation kept.
