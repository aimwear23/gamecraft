---
name: threejs-assets
description: Load and manage 3D assets in three.js - GLTFLoader with DRACOLoader, KTX2Loader and MeshoptDecoder, caching and cloning (including skinned meshes), AnimationMixer with cross-fades, disposing geometry/materials/textures to stop GPU memory leaks, and an asset size budget with an inspector script. Use when someone says "load GLB in three.js", "gltf draco", "KTX2 textures", "meshopt", "AnimationMixer", "play animation from glb", "clone skinned mesh", "three.js memory leak", "dispose three.js", or "model too big".
---

# three.js Assets: glTF, Compression, Animation, Disposal

glTF/GLB is the format three.js is built around. A production setup has one configured loader (with Draco, KTX2
and Meshopt decoders wired in), a cache so each file downloads and parses once, cheap per-instance clones, one
`AnimationMixer` per animated instance, and a disposal path for everything you remove. Check every model against a
budget before it enters the repo.

## Check first

- three.js release (`three` in `package.json`, e.g. `0.188.0` = r188). Written for **r188**; the loader APIs below
  are stable since about r150. Notes: `DRACOLoader.setDecoderConfig` is deprecated (removal planned in r194);
  `KTX2Loader.detectSupportAsync` is deprecated since r181 (use `detectSupport` after `await renderer.init()`).
- Inspect the model files first:
  `python3 scripts/glb_inspect.py public/models/hero.glb --max-mb 5 --max-tris 50000 --max-texture 2048`
  It prints triangles, draw-call estimate, texture sizes, estimated GPU memory, animations, and which decoders the
  file needs (`NEEDS DRACOLoader`, `NEEDS KTX2Loader`, `NEEDS MeshoptDecoder`). Exit code 1 means over budget.
- Where are decoder files served from? Draco and Basis need their wasm/js decoders at a URL. Look for
  `public/draco/`, `public/basis/` or a CDN path in existing code. They must match the installed three.js release.
- Existing loading code: reuse an existing loader module rather than creating loaders in many places.

## Playbook

### 1. Serve the decoders

Copy them from the installed package so versions always match (run after every three.js upgrade):

```json
// package.json
"scripts": {
  "copy-decoders": "node -e \"const fs=require('fs');for(const d of ['draco','basis'])fs.cpSync('node_modules/three/examples/jsm/libs/'+d,'public/'+d,{recursive:true})\"",
  "postinstall": "npm run copy-decoders"
}
```

`MeshoptDecoder` is a plain ES module (`three/addons/libs/meshopt_decoder.module.js`) and is bundled normally.

### 2. One configured loader

```js
// src/assets/loader.js
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';

export const manager = new THREE.LoadingManager();
let gltfLoader = null;

export function initLoaders(renderer) {
  const base = import.meta.env.BASE_URL;            // Vite: respects `base` (e.g. './' for itch.io)
  const draco = new DRACOLoader(manager).setDecoderPath(`${base}draco/`);
  const ktx2 = new KTX2Loader(manager).setTranscoderPath(`${base}basis/`).detectSupport(renderer);
  gltfLoader = new GLTFLoader(manager)
    .setDRACOLoader(draco)
    .setKTX2Loader(ktx2)
    .setMeshoptDecoder(MeshoptDecoder);
}
```

Create exactly one `KTX2Loader` and one `DRACOLoader` per app: each owns a worker pool, and several instances waste
memory and log warnings. With `WebGPURenderer`, call `initLoaders(renderer)` only after `await renderer.init()`,
because `detectSupport` queries the GPU's compressed-texture features.

Progress bar: `manager.onProgress = (url, loaded, total) => bar.style.width = `${(loaded / total) * 100}%``;
`manager.onError = (url) => console.error('Failed', url)`.

### 3. Cache once, clone per instance

```js
const cache = new Map();                            // url -> Promise<gltf>

export function loadGLTF(url) {
  if (!cache.has(url)) cache.set(url, gltfLoader.loadAsync(url));
  return cache.get(url);
}

export async function spawnModel(url) {
  const gltf = await loadGLTF(url);
  const root = SkeletonUtils.clone(gltf.scene);     // correct for skinned AND static meshes
  root.traverse((o) => {
    if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; }
  });
  return { root, clips: gltf.animations };
}
```

- `SkeletonUtils.clone` rebinds bones; plain `scene.clone()` on a skinned model gives clones that all follow the
  first skeleton (or stay in bind pose).
- Clones share geometry and materials with the cached original. That is what you want for memory; but changing
  `material.color` on one clone changes all. Clone the material for per-instance tints:
  `mesh.material = mesh.material.clone()` (and dispose that clone later).
- Hundreds of the same static prop: build an `InstancedMesh` from the cached geometry/material instead of cloning.

### 4. Animation with AnimationMixer

```js
import * as THREE from 'three';

export class Animator {
  constructor(root, clips) {
    this.mixer = new THREE.AnimationMixer(root);    // one mixer per animated instance
    this.actions = new Map(clips.map((c) => [c.name, this.mixer.clipAction(c)]));
    this.current = null;
  }
  play(name, { fade = 0.2, once = false } = {}) {   // fade seconds: starting value
    const next = this.actions.get(name);
    if (!next) { console.warn('No clip', name, [...this.actions.keys()]); return; }
    if (next === this.current) return;
    next.reset();
    next.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat, Infinity);
    next.clampWhenFinished = once;                  // hold the last frame of one-shots (death, open door)
    next.play();
    if (this.current) this.current.crossFadeTo(next, fade, false);
    this.current = next;
  }
  update(dt) { this.mixer.update(dt); }             // call every frame with seconds
  dispose(root) { this.mixer.stopAllAction(); this.mixer.uncacheRoot(root); }
}
```

```js
const { root, clips } = await spawnModel('models/hero.glb'); // sample path
scene.add(root);
const anim = new Animator(root, clips);
anim.play('Idle');                                  // clip names come from the user's file; the script lists them
anim.mixer.addEventListener('finished', (e) => { if (e.action === anim.actions.get('Attack')) anim.play('Idle'); });
// in the frame update: anim.update(dt);
```

Walk/run blending by speed: play both, then each frame set `walk.setEffectiveWeight(1 - t)` and
`run.setEffectiveWeight(t)`; also match `setEffectiveTimeScale` so feet do not slide.

### 5. Dispose everything you remove

three.js frees nothing on `scene.remove()`. GPU buffers, programs and textures stay until you call `dispose()`.

```js
// src/assets/dispose.js
const TEXTURE_KEYS = ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap', 'alphaMap',
  'bumpMap', 'displacementMap', 'lightMap', 'envMap', 'clearcoatMap', 'clearcoatNormalMap',
  'clearcoatRoughnessMap', 'sheenColorMap', 'sheenRoughnessMap', 'specularColorMap', 'specularIntensityMap',
  'transmissionMap', 'thicknessMap', 'iridescenceMap', 'iridescenceThicknessMap', 'anisotropyMap'];

export function disposeObject(root, { textures = true } = {}) {
  const seen = new Set();
  root.traverse((o) => {
    if (o.geometry && !seen.has(o.geometry)) { seen.add(o.geometry); o.geometry.dispose(); }
    if (o.isSkinnedMesh && o.skeleton) o.skeleton.dispose();  // frees the bone texture
    const mats = Array.isArray(o.material) ? o.material : o.material ? [o.material] : [];
    for (const m of mats) {
      if (seen.has(m)) continue;
      seen.add(m);
      if (textures) {
        for (const k of TEXTURE_KEYS) {
          const t = m[k];
          if (t && t.isTexture && !seen.has(t)) {
            seen.add(t);
            t.dispose();
            const img = t.source?.data;
            if (typeof ImageBitmap !== 'undefined' && img instanceof ImageBitmap) img.close(); // GLTFLoader uses ImageBitmap
          }
        }
      }
      m.dispose();
    }
  });
  root.removeFromParent();
}
```

Ownership rules (the source of most leaks and most "texture went black" bugs):
- A **clone** shares geometry/material/texture with the cache. When removing one enemy, just
  `root.removeFromParent()` and dispose its `Animator`; do not dispose shared resources.
- When a **level unloads**, dispose the cached originals once: `disposeObject((await cache.get(url)).scene)` and
  `cache.delete(url)`, after all clones are gone.
- Materials you cloned per instance: dispose those with `disposeObject(root, { textures: false })`.
- Render targets, `PMREMGenerator` outputs, `scene.environment`/`background` textures and post-processing
  composers also need `dispose()`.

Verify with `renderer.info.memory.geometries` and `renderer.info.memory.textures`: load a level, unload it, load it
again; the numbers must return to the same values.

### 6. Asset budget

Starting values (adjust to the user's target devices; measure on the weakest one):

| Item | Mobile web | Desktop web |
|---|---|---|
| First download before play | <= 10 MB | <= 30 MB |
| Hero character | 10k-30k tris, 1 material, textures <= 1024 | 30k-80k tris, textures <= 2048 |
| Prop | 500-5k tris, shares an atlas | up to 20k tris |
| Whole visible scene | <= 300k tris, <= 150 draw calls | <= 2M tris, <= 1000 draw calls |
| Texture GPU memory | <= 256 MB | <= 1 GB |
| Bones per skinned mesh | <= 64 | <= 128 |

Optimisation pipeline with the glTF-Transform CLI (needs Node; KTX2 output also needs the KTX-Software `ktx` tool on
PATH):

```bash
npx @gltf-transform/cli optimize in.glb out.glb --compress meshopt --texture-compress ktx2 --texture-size 2048
npx @gltf-transform/cli inspect out.glb             # or: python3 scripts/glb_inspect.py out.glb
```

Choices, one line each: `meshopt` decodes fastest and also compresses animation (default pick); `draco` gives the
smallest static geometry but decodes slower and does not touch animation. `ktx2` keeps textures compressed on the
GPU (big VRAM win, needs KTX2Loader); `webp` only shrinks the download and decodes to full RGBA in VRAM.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| "THREE.GLTFLoader: No DRACOLoader instance provided" | Draco-compressed file, loader not wired | `setDRACOLoader` with a valid decoder path |
| "setKTX2Loader must be called before loading KTX2 textures" | KTX2 textures, loader not wired | `setKTX2Loader(new KTX2Loader().setTranscoderPath(...).detectSupport(renderer))` |
| "setMeshoptDecoder must be called before loading compressed files" | Meshopt file | `setMeshoptDecoder(MeshoptDecoder)` |
| Decoder 404 only in the production build | Absolute `/draco/` path with a subfolder host | Build the path from `import.meta.env.BASE_URL` |
| Cloned characters frozen or all animate together | `scene.clone()` on a skinned mesh | `SkeletonUtils.clone` |
| Animation plays once then stops / snaps to T-pose | LoopOnce without `clampWhenFinished` | Set `clampWhenFinished = true` for one-shots |
| Animation does nothing | `mixer.update(dt)` not called, or mixer built on the original instead of the clone | Update every frame; one mixer per spawned root |
| Tinting one enemy tints all | Shared material | Clone the material per instance |
| GPU memory and `renderer.info.memory` keep climbing | Removed objects never disposed | `disposeObject` on level unload; dispose cached originals |
| Other instances turn black after removing one | Disposed shared textures/materials of a clone | Dispose shared resources only when the cache entry is dropped |
| Huge download, slow first load | Uncompressed 4K PNGs, raw geometry | glTF-Transform optimize; check with `glb_inspect.py` budgets |
| Textures look washed out after a manual swap | New colour texture left at `NoColorSpace`, or `flipY` wrong | `tex.colorSpace = THREE.SRGBColorSpace; tex.flipY = false` for glTF materials |

## Done when

- [ ] Every model in the repo passes `glb_inspect.py` with the agreed budget flags (exit 0).
- [ ] One `GLTFLoader` (with Draco, KTX2, Meshopt wired) is created once and reused; decoders load in dev and in a
      subfolder production build.
- [ ] Each URL downloads once (check the Network tab when spawning ten copies).
- [ ] Skinned clones animate independently; cross-fades have no pops; one-shots end on their last frame.
- [ ] Load, unload and reload a level: `renderer.info.memory.geometries` and `.textures` return to their earlier
      values.
- [ ] No three.js warnings in the console.
