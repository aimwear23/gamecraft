---
name: unity-profiling
description: Finds and fixes Unity performance problems with measurements instead of guesses - frame budgets, CPU Profiler on device builds, ProfilerMarker instrumentation, GC allocation hunting, Frame Debugger for draw calls, SRP Batcher / GPU instancing / GPU Resident Drawer, and the Memory Profiler for leaks. Use when "game is laggy", "low FPS on mobile", "stutters every few seconds", "GC spikes", "too many draw calls / batches", "memory keeps growing", "optimize performance", or "is deep profile safe".
---

# Unity profiling

Performance work is a loop: set a frame budget, capture a frame from a real build on the target device, find the
single most expensive thing, fix it, capture again. Guessing ("it's probably the shaders") wastes days. The Profiler
tells you whether the frame is CPU-bound (main thread or render thread) or GPU-bound, and that decides which tool
you open next.

## Check first

- Written for **Unity 6 (6000.x)** with URP. The Profiler, Frame Debugger and `ProfilerMarker` work the same on
  2022.3 LTS; GPU Resident Drawer and GPU occlusion culling are Unity 6 only.
- Target platform and refresh rate. Ask or read the project's requirements; don't assume 60 fps.
- Is there a reproducible test scene or save that shows the problem? Profiling an unrepeatable moment is useless.
  Build one before measuring (spawn 50 enemies, play the heavy cutscene, etc.).
- Installed packages: `com.unity.memoryprofiler` (Memory Profiler), `com.unity.performance.profile-analyzer`
  (Profile Analyzer). Install them from the Package Manager when needed; they are editor tools and don't ship.
- Check Quality settings (VSync count, target frame rate) - a capped frame rate looks like "slow" in the Profiler as
  `WaitForTargetFPS` / `Gfx.WaitForPresent`, which is idle time, not work.

## Playbook

### 1. Set the budget

| Target | Frame budget | Practical CPU/GPU target (starting value) |
|---|---|---|
| 30 fps | 33.3 ms | ~28 ms |
| 60 fps | 16.7 ms | ~14 ms desktop/console; ~11 ms mobile (thermal headroom) |
| 90 fps (VR) | 11.1 ms | ~9 ms |
| 120 fps | 8.3 ms | ~7 ms |

Mobile devices throttle when hot: aim at about 65-70% of the budget so the game holds its frame rate after 20
minutes, not just in the first one. Split the budget into rough lines (for example 60 fps desktop: gameplay
scripts 3 ms, physics 2 ms, animation 2 ms, rendering CPU 5 ms, headroom) so teams know their share.

### 2. Profile a development build on the target device

- Build with **Development Build** + **Autoconnect Profiler** (Build Profile or `BuildOptions.Development |
  BuildOptions.ConnectWithProfiler`). Editor play mode includes editor overhead (`EditorLoop`) and different
  memory behaviour - use it only for quick checks.
- Window > Analysis > Profiler, pick the device in the target dropdown, record, reproduce, stop.
- Read the CPU module in **Timeline** view first (shows main thread, render thread and job workers side by side),
  then **Hierarchy** sorted by Total ms on the worst frame.

How to read the frame:

| What dominates the main thread | Meaning | Next step |
|---|---|---|
| `Gfx.WaitForPresentOnGfxThread` / `Gfx.WaitForGfxCommandsFromMainThread` | GPU-bound or render thread bound | GPU module, Frame Debugger (step 5) |
| `PlayerLoop > Update.ScriptRunBehaviourUpdate` | Scripts | Hierarchy drill-down, markers (step 3) |
| `FixedUpdate.PhysicsFixedUpdate` | Physics | Collider counts, layer matrix, fixed timestep |
| `PreLateUpdate.DirectorUpdateAnimationBegin/End` | Animators | Culling mode, fewer Animators, tweens for props |
| `GC.Collect` spikes | Garbage collection | Step 4 |
| `WaitForTargetFPS` | Idle (frame capped) | Nothing to fix |
| `Loading.ReadObject`, `Shader.CreateGPUProgram` spikes | Loading / shader compile hitch | Preload, shader variant warmup |

### 3. Instrument your code with ProfilerMarker

Deep Profile instruments every method call; overhead is large (often several times slower) and skews results
toward small, frequently called methods. Use it only briefly in the editor to find an area, then add markers:

```csharp
using Unity.Profiling;
using UnityEngine;

public class EnemyAI : MonoBehaviour
{
    private static readonly ProfilerMarker ThinkMarker = new ProfilerMarker("EnemyAI.Think");
    private static readonly ProfilerMarker PathMarker  = new ProfilerMarker("EnemyAI.Path");

    private void Update()
    {
        using (ThinkMarker.Auto())
        {
            // decision logic
            using (PathMarker.Auto())
            {
                // path query
            }
        }
    }
}
```

- Markers cost almost nothing, show up in Hierarchy/Timeline and in Profile Analyzer, and are compiled out of
  non-development builds.
- Name them `System.Method` so they group sensibly.
- For a quick on-screen readout in a development build, read counters with `ProfilerRecorder`:

```csharp
using Unity.Profiling;
using UnityEngine;

public class PerfHud : MonoBehaviour
{
    private ProfilerRecorder mainThread, gcAlloc, drawCalls;

    private void OnEnable()
    {
        mainThread = ProfilerRecorder.StartNew(ProfilerCategory.Internal, "Main Thread", 15);
        gcAlloc    = ProfilerRecorder.StartNew(ProfilerCategory.Memory, "GC Allocated In Frame");
        drawCalls  = ProfilerRecorder.StartNew(ProfilerCategory.Render, "Draw Calls Count");
    }

    private void OnDisable() { mainThread.Dispose(); gcAlloc.Dispose(); drawCalls.Dispose(); }

    private void OnGUI()
    {
        double ms = mainThread.LastValue * 1e-6; // nanoseconds -> ms
        GUILayout.Label($"Main {ms:F1} ms | GC {gcAlloc.LastValue / 1024} KB | Draws {drawCalls.LastValue}");
    }
}
```

(OnGUI itself allocates; it is fine for a debug overlay, not for shipping UI.)

### 4. Hunt GC allocations

Goal for gameplay frames: **0 B GC Alloc per frame** in steady state (allocate during loading, not during play).

1. In the Profiler CPU module Hierarchy, sort by **GC Alloc** column.
2. Turn on **Call Stacks** (toolbar) for `GC.Alloc` samples to see the exact allocating callers without Deep Profile.
3. Fix the usual suspects:

| Allocation source | Fix |
|---|---|
| `string` concat / interpolation for UI each frame | Update text only when the value changes; `TMP_Text.SetText("{0}", value)` avoids allocations |
| LINQ (`Where`, `Select`, `ToList`) in Update | Plain `for` loops over cached lists |
| `new List<T>()` / arrays per call | Reuse a field and `Clear()`; `NonAlloc` physics queries |
| `GetComponents<T>()` returning arrays | `GetComponents(List<T>)` overload with a reused list |
| Boxing (value types in `object`, enum keys in Dictionary on older runtimes, `string.Format` args) | Generic APIs, custom comparers |
| Closures/lambdas capturing locals in hot paths | Cache delegates in fields |
| `yield return new WaitForSeconds(x)` in loops | Cache the instruction |
| `Instantiate`/`Destroy` churn | Object pooling (`UnityEngine.Pool.ObjectPool<T>`) |
| `foreach` over custom non-struct enumerators | `for` loop |

- **Incremental GC** (Player Settings > Configuration > Use incremental GC, on by default) spreads collections over
  frames; it reduces spikes but doesn't remove the cost of garbage. Still fix allocations.

### 5. Rendering: Frame Debugger and batching

Window > Analysis > **Frame Debugger** > Enable, then step through draw events. Look at:

- Number of draw calls / SRP batches and *why* a batch broke (the panel states the reason: different material,
  different shader keywords, object not SRP Batcher compatible, etc.).
- Overdraw-heavy passes (transparent particles, UI) and full-screen passes you didn't expect.
- Shadow passes: shadow casters x cascades is often the hidden draw-call multiplier.

Batching in URP, in order of preference:

| Technique | Use for | Notes |
|---|---|---|
| **SRP Batcher** (URP Asset > Rendering, on by default) | Most objects using URP/Lit or Shader Graph shaders | Reduces CPU cost per draw by keeping material data on the GPU. Shader must be compatible (Inspector shows "SRP Batcher: compatible"). Fewer *shader variants*, not fewer materials, is what matters. |
| **GPU Resident Drawer** (Unity 6, URP Asset > Rendering > GPU Resident Drawer = Instanced Drawing) | Scenes with many MeshRenderers using the same meshes | Requires Forward+ rendering path and Project Settings > Graphics > BatchRendererGroup Variants = Keep All. Not for skinned meshes. |
| **GPU instancing** (material "Enable GPU Instancing") | Many copies of the same mesh+material when SRP Batcher doesn't apply, or `Graphics.RenderMeshInstanced` for grass/debris drawn from code | An SRP Batcher-compatible object uses the SRP Batcher, not instancing |
| **Static batching** (mark static) | Non-moving level geometry with few materials | Costs memory (combined meshes) |

Other high-value rendering checks: realtime shadow distance and cascade count, number of realtime lights per
object (Forward+ removes the per-object limit), post-processing effects on mobile, render scale (URP Asset >
Quality > Render Scale 0.8 on high-DPI phones as a starting value), and transparent overdraw (Scene view >
Overdraw debug in the Rendering Debugger).

### 6. GPU-bound frames

- Profiler GPU module support varies by platform/graphics API; for detailed GPU timing use the platform's tool
  (Xcode GPU capture, Android GPU Inspector, RenderDoc, PIX, vendor tools).
- Quick test: lower Render Scale to 0.5. If frame time drops a lot, you are fill-rate/pixel bound (overdraw,
  expensive fragment shaders, post-processing). If not, you are vertex/draw bound.

### 7. Memory: leaks and bloat

1. Install the Memory Profiler package; Window > Analysis > Memory Profiler.
2. Capture a snapshot in the menu, play a level, return to the menu, capture again. **Compare** the two snapshots.
3. Objects that should be gone (level textures, enemy prefabs, Addressables bundles) but remain are leaks; the
   References panel shows who holds them (static lists, event subscriptions, unreleased Addressables handles,
   `DontDestroyOnLoad` objects).
4. Sort "All Of Memory" by size to find bloat: oversized textures (no compression, Read/Write enabled), audio set to
   Decompress On Load for long music, meshes with Read/Write.

### 8. Make the fix stick

- Record a baseline capture (save the `.data` file) before the change and compare after with Profile Analyzer
  (median and max frame time on the same marker set), not by eyeballing one frame.
- Write the result as numbers: "EnemyAI.Think 4.2 ms -> 1.1 ms on <device>, 200 enemies".
- Add a performance test or an automated soak run later if the problem was severe.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Profiler shows numbers far worse than the build feels | Profiling in the editor or with Deep Profile | Development build on device, markers instead of Deep Profile |
| "Huge spike in WaitForTargetFPS" | Frame cap/VSync idle time | Not a problem; look at real work |
| Stutter every few seconds | GC collections from per-frame allocations | Sort by GC Alloc, enable Call Stacks, remove allocations |
| Many draw calls despite same material | Different keywords/variants, SRP Batcher incompatible shader, MaterialPropertyBlock breaking SRP Batcher | Frame Debugger batch-break reason; unify variants; avoid MPB with SRP Batcher |
| Fast at start, slow after minutes on phone | Thermal throttling | Budget at ~65-70%, lower render scale/effects |
| Memory climbs each level load | References held by statics/events/handles | Snapshot compare, follow References |
| Optimisation "didn't help" | Fixed something not on the critical path (GPU-bound frame, CPU fix) | Identify bound first (step 2 table) |
| Hitch on first use of an effect | Shader compile / asset load at first use | Preload; warm up shader variants during loading |

## Done when

- [ ] A frame budget for the target device is written down and agreed.
- [ ] The problem was reproduced in a development build on the target device and captured.
- [ ] The frame is classified (CPU main / render thread / GPU bound) and the top cost is named with ms.
- [ ] Custom ProfilerMarkers cover the systems you changed.
- [ ] Steady-state gameplay shows no per-frame GC allocations from project code.
- [ ] Before/after numbers on the same scene and device show the improvement (Profile Analyzer or saved captures).
- [ ] For memory work: two snapshots taken around a level load/unload show no retained level assets.
