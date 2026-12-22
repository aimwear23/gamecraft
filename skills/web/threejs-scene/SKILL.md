---
name: threejs-scene
description: Set up a three.js game scene correctly - WebGLRenderer, scene and camera, resize handling with pixel-ratio caps, lights and environment, colour management and tone mapping, OrbitControls, animation loop with THREE.Timer and a fixed step, shadows, and when to use WebGPURenderer. Use when someone says "three.js setup", "three.js scene is dark / washed out", "canvas stretched on resize", "OrbitControls", "THREE.Clock deprecated", "requestAnimationFrame three.js", "tone mapping", or "WebGPURenderer".
---

# three.js Scene Setup

A three.js game is a renderer drawing one scene through one camera every frame. Most "it looks wrong" bugs come from
three settings that must agree: output colour space, texture colour spaces and tone mapping. Most "it feels wrong"
bugs come from a loop that moves things per frame instead of per second. This skill gives a setup where all of
those are right from the first commit.

## Check first

- `package.json`: `three` version (npm `0.188.0` = release r188). Written for **three.js r188**; works from about
  r163 except where noted: `THREE.Timer` is in core in current releases (older releases ship it as
  `three/addons/misc/Timer.js`; import it from there if `THREE.Timer` is undefined), `THREE.Clock` is deprecated
  since r183, `RGBELoader` since r180 (use `HDRLoader`), `PCFSoftShadowMap` since r186.
  three.js breaks small APIs every release: when upgrading several releases, read each release's migration notes
  on the three.js GitHub wiki ("Migration Guide") and grep for the removed names.
- Imports: addons come from `three/addons/...` (alias of `three/examples/jsm/...`). If you see
  `THREE.OrbitControls` on a global `THREE`, the project uses an outdated script-tag setup; move to ES modules.
- Is a wrapper in use (React Three Fiber, TresJS, Threlte)? Then the wrapper owns renderer and loop; apply only the
  colour, lighting and controls advice through its props.
- Game type: orbit-style viewer, third-person follow, first-person? OrbitControls is right only for the first;
  for the others write a follow camera (step 7).

## Playbook

### 1. Page

```html
<body style="margin:0; overflow:hidden; background:#000">
  <canvas id="c" style="display:block; width:100vw; height:100dvh; touch-action:none"></canvas>
  <script type="module" src="/src/main.js"></script>
</body>
```

Let CSS decide the canvas size; JavaScript only sets the drawing-buffer size to match.

### 2. Renderer, scene, camera

```js
// src/main.js
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2)); // cap: 3x phones cost 2.25x fragment work
renderer.outputColorSpace = THREE.SRGBColorSpace;   // default; set explicitly so nobody "fixes" it
renderer.toneMapping = THREE.ACESFilmicToneMapping; // filmic highlight roll-off
renderer.toneMappingExposure = 1.0;                 // starting value; tune per scene
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;       // PCFSoftShadowMap is deprecated since r186

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x87a7c7);
scene.fog = new THREE.Fog(0x87a7c7, 30, 120);       // also hides the far-plane cutoff (starting values)

const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 500); // fov, aspect (set on resize), near, far
camera.position.set(6, 5, 8);
```

Near/far: keep `far / near` under about 10,000 to avoid z-fighting; a near plane of 0.01 with far 10,000 flickers.

Tone mapping choice, one line each: `ACESFilmicToneMapping` punchy and saturated (common game look);
`AgXToneMapping` handles very bright lights without hue shifts; `NeutralToneMapping` keeps base colours closest to
the authored texture (good for stylised/product looks); `NoToneMapping` only for unlit/UI scenes.

### 3. Resize correctly

```js
function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (canvas.width !== Math.floor(w * renderer.getPixelRatio()) ||
      canvas.height !== Math.floor(h * renderer.getPixelRatio())) {
    renderer.setSize(w, h, false);                  // false: do not write CSS size; CSS owns layout
    camera.aspect = w / h;
    camera.updateProjectionMatrix();                // forgetting this stretches the image
  }
}
new ResizeObserver(resize).observe(canvas);
resize();
```

Also re-apply `setPixelRatio` when `devicePixelRatio` changes (window moved between monitors) by listening to
`matchMedia(`(resolution: ${devicePixelRatio}dppx)`)` `change`, then call `resize()`.

### 4. Lights and environment (PBR needs an environment)

`MeshStandardMaterial`/`MeshPhysicalMaterial` look flat and dark with only direct lights. Give the scene an
environment map for reflections and ambient fill:

```js
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture; // neutral studio lighting
pmrem.dispose();

const hemi = new THREE.HemisphereLight(0xdfe8ff, 0x3a2f28, 0.6);          // sky, ground, intensity (starting)
const sun = new THREE.DirectionalLight(0xffffff, 2.5);                     // intensity in physical units
sun.position.set(10, 20, 8);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);                 // 1024 on mobile
Object.assign(sun.shadow.camera, { left: -20, right: 20, top: 20, bottom: -20, near: 1, far: 60 });
sun.shadow.bias = -0.0005;                          // starting value: raise if "shadow acne" stripes appear
sun.shadow.normalBias = 0.02;
scene.add(hemi, sun, sun.target);
```

For a real sky/IBL, load an `.hdr` with `HDRLoader` (`three/addons/loaders/HDRLoader.js`; it replaced
`RGBELoader` in r180), set `texture.mapping = THREE.EquirectangularReflectionMapping`, and assign it to
`scene.environment` (and `scene.background` if you want it visible).

Shadow camera bounds should hug the play area: too large makes blurry shadows, too small cuts them off. Debug with
`scene.add(new THREE.CameraHelper(sun.shadow.camera))`. For a moving player, move `sun` and `sun.target` with
the player each frame so the shadow box follows.

Every mesh that should cast or receive shadows needs `mesh.castShadow = true` / `mesh.receiveShadow = true`.

### 5. Colour management rules

- `ColorManagement.enabled` is `true` by default; leave it. Hex colours and CSS strings in code are treated as sRGB
  and converted to the linear working space for you.
- Textures you load yourself: set `tex.colorSpace = THREE.SRGBColorSpace` for colour data (base colour/albedo,
  emissive, sprites, UI). Leave data textures (normal, roughness, metalness, AO, height) at the default
  `NoColorSpace`. glTF loaders set this correctly already.
- One output transform: the renderer does tone mapping and sRGB output. Do not also add a gamma-correction pass or
  set textures to linear "to brighten them".
- With post-processing on WebGL (`EffectComposer`), put `OutputPass` last; it applies tone mapping and colour space
  conversion once at the end.

### 6. Animation loop with Timer and a fixed step

`renderer.setAnimationLoop` is the loop (it also works in WebXR). `THREE.Timer` replaces the deprecated `Clock`:
call `update()` once per frame, then read `getDelta()` as often as needed. `connect(document)` uses the Page
Visibility API so a hidden tab does not produce a huge delta on return.

```js
const controls = new OrbitControls(camera, canvas);
controls.target.set(0, 1, 0);
controls.enableDamping = true;                      // smooth; requires controls.update() every frame
controls.minDistance = 3; controls.maxDistance = 30;
controls.maxPolarAngle = Math.PI * 0.48;            // never orbit below the ground

const timer = new THREE.Timer();
timer.connect(document);
const STEP = 1 / 60;                                // gameplay/physics rate
let acc = 0;

renderer.setAnimationLoop((timestamp) => {
  timer.update(timestamp);
  const dt = Math.min(timer.getDelta(), 0.25);      // clamp stalls
  acc += dt;
  while (acc >= STEP) { fixedUpdate(STEP); acc -= STEP; }
  frameUpdate(dt, acc / STEP);                      // animations, camera smoothing, interpolation
  controls.update(dt);                              // dt scales autoRotate; damping is per call (feels
                                                    // slightly snappier at 144 Hz than at 60 Hz)
  renderer.render(scene, camera);
});

function fixedUpdate(dt) { /* movement, physics, game rules: speeds in units per second * dt */ }
function frameUpdate(dt, alpha) { /* mixer.update(dt), lerp visuals toward physics state by alpha */ }
```

Pause: `renderer.setAnimationLoop(null)`; resume by passing the callback again and calling `timer.reset()`.

### 7. Follow camera for games (instead of OrbitControls)

```js
const camOffset = new THREE.Vector3(0, 4, 8);       // behind and above the player (starting value)
const camTarget = new THREE.Vector3();
const desired = new THREE.Vector3();
function updateFollowCamera(player, dt) {
  desired.copy(camOffset).applyQuaternion(player.quaternion).add(player.position);
  const k = 1 - Math.exp(-6 * dt);                  // 6 = stiffness (starting value); exp keeps it Hz-independent
  camera.position.lerp(desired, k);
  camTarget.lerp(player.position, k);
  camera.lookAt(camTarget.x, camTarget.y + 1, camTarget.z);
}
```

### 8. Keep it fast from day one

- Watch `renderer.info.render.calls` (draw calls) and `renderer.info.render.triangles`; a mobile budget is roughly
  100-200 draw calls and under 300k triangles per frame (starting values; profile the target device).
- Many copies of one mesh (trees, rocks, bullets): `THREE.InstancedMesh`, one draw call for all.
- Reuse `Vector3`/`Quaternion`/`Matrix4` objects in hot paths (module-level temporaries like `desired` above);
  allocating per frame causes GC stutters.
- Disable shadows on small props; use `castShadow` only on objects whose shadow you notice.
- Teardown (route change, scene switch): `renderer.setAnimationLoop(null); controls.dispose(); renderer.dispose();`
  and dispose geometries/materials/textures (see the `threejs-assets` skill for a full disposal helper).

### 9. WebGPURenderer: when and how

`WebGPURenderer` (import from `three/webgpu`) runs on WebGPU and automatically falls back to a WebGL 2 backend.
Use it for new projects that want compute shaders, TSL node materials or its newer post-processing. Stay on
`WebGLRenderer` if the project uses `ShaderMaterial`/`RawShaderMaterial`, `onBeforeCompile`, or `EffectComposer`
passes: those are WebGL-only and must be rewritten in TSL to move.

```js
import * as THREE from 'three/webgpu';              // the whole namespace comes from three/webgpu
const renderer = new THREE.WebGPURenderer({ canvas, antialias: true });
await renderer.init();                              // required before the first render/compile call
renderer.setAnimationLoop(loop);                    // same loop as above
```

Post-processing on WebGPU uses `THREE.RenderPipeline` (named `PostProcessing` before r183) with TSL nodes
(`pass(scene, camera)` from `three/tsl`). Do not mix `three` and `three/webgpu` imports in one app; pick one
namespace or you get two copies of core classes.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Image stretched after resizing | Camera aspect not updated | Set `camera.aspect` and call `updateProjectionMatrix()` in resize |
| Blurry on retina, or 15 fps on phones | Pixel ratio 1, or uncapped 3 | `setPixelRatio(Math.min(devicePixelRatio, 2))` |
| Colours washed out / too pale | Colour texture left at `NoColorSpace`, or double gamma (extra pass) | `SRGBColorSpace` on colour maps only; one `OutputPass` |
| Scene too dark and flat with Standard materials | No environment map | `scene.environment` from `RoomEnvironment` or an HDR |
| Bright areas clip to flat white | `NoToneMapping` with strong lights | ACES/AgX tone mapping, lower exposure |
| Stripy "shadow acne" or detached "peter-panning" shadows | Shadow bias wrong | Tune `bias` (small negative) and `normalBias` |
| Shadows blurry or cut off | Shadow camera box too big or too small | Fit `left/right/top/bottom` to the play area; move with the player |
| Flickering overlapping faces far away | Huge `far / near` ratio | Raise `near`, lower `far` |
| Movement speed changes with monitor Hz | Moving per frame without `dt` | Fixed step with `Timer` |
| Console: "Clock: This module has been deprecated" | Using `THREE.Clock` on r183+ | Switch to `THREE.Timer` + `update(timestamp)` |
| OrbitControls damping has no effect | `controls.update()` not called every frame | Call it in the loop |
| "WebGPURenderer: .render() called before the backend is initialized" | Render before `await renderer.init()` | Await `init()` |
| GPU memory grows on every level change | Geometries/materials/textures never disposed | Dispose on teardown (threejs-assets) |

## Done when

- [ ] Resizing the window (and rotating a phone) keeps proportions correct with no stretching or blur.
- [ ] Colours match the source art: colour textures in sRGB, data textures not; exactly one tone-mapping/output step.
- [ ] Standard materials are lit by an environment map; shadows (if used) have no acne and fit the play area.
- [ ] Gameplay speed is identical at 60 and 120+ Hz; hiding the tab and returning causes no jump.
- [ ] No deprecation warnings in the console for the installed three.js release.
- [ ] `renderer.info.render.calls` and triangle counts are known and within the target device budget.
- [ ] Teardown stops the loop and disposes the renderer and controls.
